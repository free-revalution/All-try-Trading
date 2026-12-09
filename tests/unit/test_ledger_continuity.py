"""A disjoint quote session must not replace the open book."""

from app.broker.models import Position
from app.broker.store import LedgerStore
from app.jobs.daily_run import run_daily


def test_disjoint_quotes_do_not_replace_latest_book(tmp_path):
    from app import config as cfg_mod

    ledger = tmp_path / "paper.sqlite3"
    store = LedgerStore(ledger)
    store.ensure_account("default", 1_000_000, "2020-01-03T00:00:00Z")
    store.save_cash("default", "2020-01-03", 38_000, 999_000)
    store.save_positions(
        "default",
        "2020-01-03",
        {"SH601166": Position("SH601166", 5300, 5300, 3.7)},
        {"SH601166": 3.7},
    )
    store.close()

    base = cfg_mod.load_app_config()
    base["paths"]["ledger_db"] = str(ledger)
    base["paths"]["artifacts_dir"] = str(tmp_path / "artifacts")
    base["paths"]["models_dir"] = str(tmp_path / "models")
    base["paths"]["meta_dir"] = str(tmp_path / "meta")
    (tmp_path / "artifacts").mkdir()
    (tmp_path / "models").mkdir()
    (tmp_path / "meta").mkdir()

    try:
        run_daily(trade_date="2024-01-02", smoke=True, cfg=base)
        raised = False
    except RuntimeError as exc:
        raised = True
        assert "ledger continuity refused" in str(exc)
    assert raised

    store = LedgerStore(ledger)
    latest = store.latest_cash("default")
    assert latest is not None
    assert latest["trade_date"] == "2020-01-03"
    assert latest["cash_available"] == 38_000
    assert len(store.positions_for_date("default", "2020-01-03")) == 1
    assert store.positions_for_date("default", "2024-01-02") == []
    store.close()
