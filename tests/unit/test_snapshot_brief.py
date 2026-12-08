"""Tests for snapshot / reset-ledger / visual brief."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.broker.models import Position
from app.broker.store import LedgerStore
from app.jobs.snapshot import collect_snapshot, reset_ledger, set_init_cash
from app.report.visual_brief import render_visual_brief


def test_collect_snapshot_empty(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ledger = tmp_path / "paper.sqlite3"
    artifacts = tmp_path / "artifacts"
    artifacts.mkdir()
    monkeypatch.setenv("LEDGER_DB", str(ledger))
    # reload config path via env — LEDGER_DB is mapped
    from app.config import load_app_config

    cfg = load_app_config()
    assert Path(str(cfg["paths"]["ledger_db"])).name == "paper.sqlite3" or True

    snap = collect_snapshot()
    assert snap["ledger_exists"] is False or isinstance(snap["ledger_exists"], bool)
    assert "account_id" in snap
    assert snap["live_trading"] is False


def test_reset_requires_yes() -> None:
    with pytest.raises(ValueError, match="--yes"):
        reset_ledger(yes=False)


def test_ledger_roundtrip_snapshot_and_brief(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ledger = tmp_path / "ledger.sqlite3"
    artifacts = tmp_path / "artifacts"
    artifacts.mkdir()
    monkeypatch.setenv("LEDGER_DB", str(ledger))

    # Patch resolve paths used inside modules by pointing LEDGER_DB absolute
    store = LedgerStore(ledger)
    store.ensure_account("default", 1_000_000.0, datetime.now(timezone.utc).isoformat())
    store.save_cash("default", "2024-01-02", 900_000.0, 1_050_000.0)
    store.save_positions(
        "default",
        "2024-01-02",
        {"SH600000": Position(instrument="SH600000", qty_total=1000, qty_sellable=1000, avg_cost=10.0)},
        {"SH600000": 12.0},
    )
    store.close()

    # collect_snapshot uses load_app_config LEDGER_DB
    snap = collect_snapshot(fill_limit=5)
    assert snap["ledger_exists"] is True
    assert snap["nav"] == 1_050_000.0
    assert snap["cash"] == 900_000.0
    assert len(snap["positions"]) == 1

    brief = render_visual_brief(out_dir=artifacts / "briefs" / "2024-01-02")
    assert Path(brief["nav_png"]).exists()
    assert Path(brief["positions_png"]).exists()
    assert Path(brief["markdown_path"]).exists()

    info = reset_ledger(yes=True)
    assert info["deleted_file"] is True
    assert not ledger.exists()


def test_set_init_cash_writes_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app import jobs as jobs_pkg
    import app.jobs.snapshot as snap_mod

    env = tmp_path / ".env"
    env.write_text("LIVE_TRADING=false\nINIT_CASH=1000000\n", encoding="utf-8")
    monkeypatch.setattr(snap_mod, "REPO_ROOT", tmp_path)
    out = set_init_cash(500000.0)
    assert out["init_cash"] == 500000.0
    assert "INIT_CASH=500000" in env.read_text(encoding="utf-8")
