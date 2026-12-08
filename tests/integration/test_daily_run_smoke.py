from pathlib import Path

from app.jobs.daily_run import run_daily


def test_daily_run_smoke(tmp_path, monkeypatch):
    # isolate ledger/artifacts via env overrides on a copied config would be heavy;
    # use default paths under repo — clean ledger file name via monkeypatch resolve
    from app import config as cfg_mod

    ledger = tmp_path / "paper.sqlite3"
    arts = tmp_path / "artifacts"
    models = tmp_path / "models"
    meta = tmp_path / "meta"
    arts.mkdir()
    models.mkdir()
    meta.mkdir()

    base = cfg_mod.load_app_config()
    base["paths"]["ledger_db"] = str(ledger)
    base["paths"]["artifacts_dir"] = str(arts)
    base["paths"]["models_dir"] = str(models)
    base["paths"]["meta_dir"] = str(meta)

    path = run_daily(trade_date="2024-01-02", smoke=True, cfg=base)
    assert path.exists()
    assert "纸面交易日报" in path.read_text(encoding="utf-8")
    assert ledger.exists()
