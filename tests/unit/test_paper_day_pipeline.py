"""paper-day pipeline with local Baostock cache (no network)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from app.data_ingest.baostock_quotes import save_cached_bars
from app.jobs.daily_run import run_daily
from app.jobs.paper_day import run_paper_day
from app.research.mvp_scores import write_mvp_pred


def _bars_two_days() -> pd.DataFrame:
    rows = []
    # enough names for topk and continuity across two sessions
    instruments = [f"SH60000{i}" for i in range(5)] + [f"SZ00000{i}" for i in range(5)]
    for i, d in enumerate(["2024-06-03", "2024-06-04"]):
        for j, inst in enumerate(instruments):
            close = 8.0 + i * 0.2 + j * 0.1
            rows.append(
                {
                    "trade_date": d,
                    "instrument": inst,
                    "open": close,
                    "high": close + 0.1,
                    "low": close - 0.1,
                    "close": close,
                    "pre_close": close - 0.05,
                    "volume": 1_000_000.0,
                    "amount": 1_000_000.0 * close,
                    "tradestatus": "1",
                }
            )
    return pd.DataFrame(rows)


def _cfg(tmp_path: Path, cache: Path) -> dict:
    ledger = tmp_path / "paper.sqlite3"
    arts = tmp_path / "artifacts"
    models = tmp_path / "models"
    meta = tmp_path / "meta"
    for p in (arts, models, meta):
        p.mkdir(parents=True, exist_ok=True)
    return {
        "app": {"live_trading": False, "timezone": "Asia/Shanghai", "name": "test"},
        "paths": {
            "qlib_provider_uri": str(tmp_path / "qlib"),
            "meta_dir": str(meta),
            "ledger_db": str(ledger),
            "artifacts_dir": str(arts),
            "models_dir": str(models),
            "market_cache_dir": str(cache),
        },
        "paper": {
            "init_cash": 1_000_000.0,
            "account_id": "default",
            "deal_price": "close",
            "allow_short": False,
            "allow_margin": False,
        },
        "universe": {"market": "csi300", "include_etf": True, "etf_whitelist": [], "benchmark": "SH000300"},
        "data_source": {"primary": "baostock"},
        "research": {"mvp_score_lookback": 1},
    }


def test_daily_run_from_baostock_cache(tmp_path: Path):
    cache = tmp_path / "baostock"
    save_cached_bars(_bars_two_days(), cache)
    cfg = _cfg(tmp_path, cache)
    write_mvp_pred(cfg=cfg, trade_date="2024-06-03", lookback=1)
    path = run_daily(trade_date="2024-06-03", smoke=False, cfg=cfg)
    assert path.exists()
    assert cfg["paths"]["ledger_db"]
    assert Path(cfg["paths"]["ledger_db"]).exists()


def test_open_book_syncs_before_reset(tmp_path: Path, monkeypatch):
    from app.jobs import paper_day as pd_mod

    cfg = _cfg(tmp_path, tmp_path / "baostock")
    calls: list[str] = []

    def fake_sync(**kwargs):
        calls.append("sync")
        return {"ok": True, "latest_trade_date": "2024-06-04", "n_new_rows": 10}

    def fake_reset(**kwargs):
        calls.append("reset")
        return {"mode": "file_delete"}

    def fake_day(**kwargs):
        calls.append("day")
        assert kwargs.get("skip_sync") is True
        return {"ok": True, "trade_date": "2024-06-04"}

    monkeypatch.setattr(pd_mod, "sync_quotes", fake_sync)
    monkeypatch.setattr(pd_mod, "reset_ledger", fake_reset)
    monkeypatch.setattr(pd_mod, "run_paper_day", fake_day)
    monkeypatch.setattr(pd_mod, "latest_trade_date_in_cache", lambda *_a, **_k: "2024-06-04")

    out = pd_mod.open_new_book(yes=True, cfg=cfg)
    assert out["ok"] is True
    assert calls == ["sync", "reset", "day"]


def test_open_book_skip_sync_uses_cache(tmp_path: Path, monkeypatch):
    from app.jobs import paper_day as pd_mod

    cache = tmp_path / "baostock"
    save_cached_bars(_bars_two_days(), cache)
    cfg = _cfg(tmp_path, cache)
    calls: list[str] = []

    def fake_sync(**kwargs):
        calls.append("sync")
        return {"ok": True, "latest_trade_date": "2024-06-04", "n_new_rows": 1}

    def fake_reset(**kwargs):
        calls.append("reset")
        return {"mode": "file_delete"}

    def fake_day(**kwargs):
        calls.append("day")
        return {"ok": True, "trade_date": kwargs.get("trade_date")}

    monkeypatch.setattr(pd_mod, "sync_quotes", fake_sync)
    monkeypatch.setattr(pd_mod, "reset_ledger", fake_reset)
    monkeypatch.setattr(pd_mod, "run_paper_day", fake_day)

    out = pd_mod.open_new_book(yes=True, cfg=cfg, skip_sync=True)
    assert out["ok"] is True
    assert calls == ["reset", "day"]
    assert out["sync"]["skipped"] is True


def test_open_book_refuses_reset_when_sync_empty(tmp_path: Path, monkeypatch):
    from app.jobs import paper_day as pd_mod

    cfg = _cfg(tmp_path, tmp_path / "baostock")
    monkeypatch.setattr(
        pd_mod,
        "sync_quotes",
        lambda **kwargs: {"ok": True, "latest_trade_date": None, "n_new_rows": 0},
    )
    reset_called = {"n": 0}

    def fake_reset(**kwargs):
        reset_called["n"] += 1
        return {}

    monkeypatch.setattr(pd_mod, "reset_ledger", fake_reset)
    try:
        pd_mod.open_new_book(yes=True, cfg=cfg)
        assert False, "expected RuntimeError"
    except RuntimeError as exc:
        assert "refusing to reset" in str(exc)
    assert reset_called["n"] == 0


def test_paper_day_skip_sync_two_sessions(tmp_path: Path, monkeypatch):
    cache = tmp_path / "baostock"
    save_cached_bars(_bars_two_days(), cache)
    cfg = _cfg(tmp_path, cache)

    # collect_snapshot reads global config; patch it for snapshot fields in return
    from app.jobs import snapshot as snap_mod
    from app.jobs import paper_day as pd_mod

    monkeypatch.setattr(snap_mod, "load_app_config", lambda: cfg)
    monkeypatch.setattr(pd_mod, "load_app_config", lambda: cfg)
    monkeypatch.setattr(pd_mod, "collect_snapshot", lambda: {
        "trade_date": "2024-06-03",
        "cash": 1.0,
        "nav": 1.0,
        "positions": [],
        "live_trading": False,
    })

    day1 = run_paper_day(
        trade_date="2024-06-03",
        cfg=cfg,
        skip_sync=True,
        lookback=1,
    )
    assert day1["ok"] is True
    assert day1["trade_date"] == "2024-06-03"

    monkeypatch.setattr(pd_mod, "collect_snapshot", lambda: {
        "trade_date": "2024-06-04",
        "cash": 1.0,
        "nav": 1.0,
        "positions": [{"instrument": "SH600000"}],
        "live_trading": False,
    })
    day2 = run_paper_day(
        trade_date="2024-06-04",
        cfg=cfg,
        skip_sync=True,
        lookback=1,
    )
    assert day2["ok"] is True
    assert day2["trade_date"] == "2024-06-04"
