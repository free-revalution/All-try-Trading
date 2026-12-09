"""Baostock cache + MVP momentum scores (no network)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from app.data_ingest.baostock_quotes import (
    from_baostock_code,
    load_cached_bars,
    quotes_from_baostock_cache,
    save_cached_bars,
    sync_baostock_daily,
    to_baostock_code,
)
from app.research.mvp_scores import momentum_scores_from_bars, write_mvp_pred


def test_code_roundtrip():
    assert to_baostock_code("SH600000") == "sh.600000"
    assert to_baostock_code("SZ000001") == "sz.000001"
    assert from_baostock_code("sh.600000") == "SH600000"
    assert from_baostock_code("sz.000001") == "SZ000001"


def _sample_bars() -> pd.DataFrame:
    rows = []
    for i, d in enumerate(["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"]):
        for j, inst in enumerate(["SH600000", "SZ000001"]):
            close = 10.0 + i + j
            rows.append(
                {
                    "trade_date": d,
                    "instrument": inst,
                    "open": close,
                    "high": close,
                    "low": close,
                    "close": close,
                    "pre_close": close - 0.5,
                    "volume": 1000.0,
                    "amount": 10000.0,
                    "tradestatus": "1",
                }
            )
    return pd.DataFrame(rows)


def test_cache_quotes_roundtrip(tmp_path: Path):
    save_cached_bars(_sample_bars(), tmp_path)
    loaded = load_cached_bars(tmp_path)
    assert len(loaded) == 8
    q = quotes_from_baostock_cache(tmp_path, "2024-01-05")
    assert set(q) == {"SH600000", "SZ000001"}
    assert q["SH600000"]["close"] == pytest.approx(13.0)
    assert q["SH600000"]["pre_close"] == pytest.approx(12.5)


def test_momentum_scores_order():
    bars = _sample_bars()
    pred = momentum_scores_from_bars(bars, "2024-01-05", lookback=2)
    assert not pred.empty
    assert set(pred["instrument"]) == {"SH600000", "SZ000001"}
    # both rose; relative ranks still present
    assert pred["score"].notna().all()


def test_write_mvp_pred(tmp_path: Path, monkeypatch):
    cache = tmp_path / "baostock"
    models = tmp_path / "models"
    models.mkdir()
    save_cached_bars(_sample_bars(), cache)

    cfg = {
        "paths": {
            "market_cache_dir": str(cache),
            "models_dir": str(models),
        }
    }
    info = write_mvp_pred(cfg=cfg, trade_date="2024-01-05", lookback=2)
    assert info["ok"] is True
    assert Path(info["pred_path"]).exists()
    assert info["n_scores"] == 2


class _Ok:
    error_code = "0"
    error_msg = "success"


class _Hs300Rs(_Ok):
    fields = ["updateDate", "code", "code_name"]

    def __init__(self):
        self._rows = [["2024-01-05", "sh.600000", "浦发银行"], ["2024-01-05", "sz.000001", "平安银行"]]
        self._i = 0

    def next(self):
        if self._i >= len(self._rows):
            return False
        self._i += 1
        return True

    def get_row_data(self):
        return self._rows[self._i - 1]


class _HistRs(_Ok):
    fields = [
        "date",
        "code",
        "open",
        "high",
        "low",
        "close",
        "preclose",
        "volume",
        "amount",
        "tradestatus",
    ]

    def __init__(self, code: str):
        self._rows = [
            ["2024-01-04", code, "10", "10", "10", "10", "9.5", "100", "1000", "1"],
            ["2024-01-05", code, "11", "11", "11", "11", "10", "100", "1100", "1"],
        ]
        self._i = 0

    def next(self):
        if self._i >= len(self._rows):
            return False
        self._i += 1
        return True

    def get_row_data(self):
        return self._rows[self._i - 1]


def test_sync_baostock_daily_mocked(tmp_path: Path):
    cfg = {
        "paths": {"market_cache_dir": str(tmp_path)},
        "universe": {"etf_whitelist": []},
    }

    def login():
        return _Ok()

    def logout():
        return _Ok()

    def query_hist(code, fields, start_date=None, end_date=None, frequency="d", adjustflag="3"):
        return _HistRs(code)

    info = sync_baostock_daily(
        cfg=cfg,
        days_back=10,
        end_date="2024-01-05",
        instruments=["SH600000", "SZ000001"],
        login_fn=login,
        logout_fn=logout,
        query_fn=query_hist,
    )
    assert info["ok"] is True
    assert info["latest_trade_date"] == "2024-01-05"
    assert info["n_new_rows"] == 4
    q = quotes_from_baostock_cache(tmp_path, "2024-01-05")
    assert q["SH600000"]["close"] == pytest.approx(11.0)
