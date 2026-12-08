"""Config validation tests (Phase 1)."""

from __future__ import annotations

import pytest

from app.config import apply_env_overrides, validate_config


def test_reject_live_trading():
    cfg = {"paper": {"init_cash": 1e6}, "app": {"live_trading": True}}
    with pytest.raises(RuntimeError, match="paper-trading only"):
        validate_config(cfg)


def test_init_cash_positive():
    cfg = {"paper": {"init_cash": 0}, "app": {"live_trading": False}}
    with pytest.raises(ValueError, match="init_cash"):
        validate_config(cfg)


def test_env_override_init_cash(monkeypatch):
    cfg = {
        "paper": {"init_cash": 1_000_000.0},
        "app": {"live_trading": False, "timezone": "Asia/Shanghai"},
        "paths": {"qlib_provider_uri": "data/qlib/cn_data", "ledger_db": "data/ledger/paper.sqlite3"},
        "data_source": {"primary": "community_pack"},
    }
    monkeypatch.setenv("INIT_CASH", "2500000")
    apply_env_overrides(cfg)
    assert cfg["paper"]["init_cash"] == 2_500_000.0
