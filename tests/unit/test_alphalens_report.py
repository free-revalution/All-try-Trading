"""Phase 4 alphalens helpers — synthetic prices/factors (no Qlib required)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.research.alphalens_report import (
    build_factor_data,
    pred_frame_to_factor,
    run_alphalens_report,
    summarize_factor_data,
    write_markdown_report,
)


pytest.importorskip("alphalens")


def _synthetic(n_days: int = 40, n_assets: int = 20, seed: int = 7):
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2020-01-02", periods=n_days)
    assets = [f"S{i:04d}" for i in range(n_assets)]
    # random-walk prices
    rets = rng.normal(0.0005, 0.02, size=(n_days, n_assets))
    prices = 100 * np.exp(np.cumsum(rets, axis=0))
    px = pd.DataFrame(prices, index=dates, columns=assets)
    # factor ≈ next-day return + noise (mild predictive signal)
    rows = []
    for i, d in enumerate(dates[:-2]):
        for j, a in enumerate(assets):
            fwd = float(px.iloc[i + 1, j] / px.iloc[i, j] - 1.0)
            score = fwd + float(rng.normal(0, 0.01))
            rows.append({"datetime": d.strftime("%Y-%m-%d"), "instrument": a, "score": score})
    pred = pd.DataFrame(rows)
    return pred, px


def test_pred_frame_to_factor_multiindex():
    pred, _ = _synthetic(n_days=10, n_assets=5)
    s = pred_frame_to_factor(pred)
    assert isinstance(s.index, pd.MultiIndex)
    assert s.name == "factor"
    assert len(s) == len(pred)


def test_build_and_summarize_ic(tmp_path: Path):
    pred, px = _synthetic()
    factor = pred_frame_to_factor(pred)
    fd = build_factor_data(factor, px, quantiles=5, periods=(1, 5))
    summary = summarize_factor_data(fd)
    assert summary["n_assets"] >= 5
    assert "1D" in summary["ic_mean"] or any("1" in k for k in summary["ic_mean"])
    md = write_markdown_report(summary, tmp_path / "alphalens_report.md")
    text = md.read_text(encoding="utf-8")
    assert "IC mean" in text
    assert summary["n_rows"] > 0


def test_run_alphalens_report_with_prices(tmp_path: Path):
    pred, px = _synthetic()
    pred_path = tmp_path / "pred.parquet"
    pred.to_parquet(pred_path, index=False)
    out = tmp_path / "phase4"
    summary = run_alphalens_report(
        pred_path=pred_path,
        prices=px,
        out_dir=out,
        quantiles=5,
        periods=(1, 5),
        max_assets=20,
    )
    assert Path(summary["json_path"]).exists()
    assert Path(summary["markdown_path"]).exists()
    # mild positive IC expected from construction
    ic_vals = list(summary["ic_mean"].values())
    assert any(v == v for v in ic_vals)  # not all NaN
