import pickle
from pathlib import Path

import pandas as pd

from app.research.predict import (
    _normalize_pred_obj,
    export_pred_from_mlruns,
    filter_pred_for_universe,
    save_pred_latest,
)


def test_normalize_multiindex_series():
    idx = pd.MultiIndex.from_product(
        [["2020-01-02", "2020-01-03"], ["SH600000", "SZ000001"]],
        names=["datetime", "instrument"],
    )
    s = pd.Series([0.1, 0.2, -0.1, 0.0], index=idx, name="score")
    df = _normalize_pred_obj(s)
    assert list(df.columns) == ["datetime", "instrument", "score"]
    assert len(df) == 4


def test_export_and_filter(tmp_path: Path):
    idx = pd.MultiIndex.from_tuples(
        [("2020-01-02", "SH600000"), ("2020-01-02", "SZ000001")],
        names=["datetime", "instrument"],
    )
    s = pd.Series([0.5, -0.2], index=idx)
    ml = tmp_path / "mlruns" / "1" / "run" / "artifacts"
    ml.mkdir(parents=True)
    with open(ml / "pred.pkl", "wb") as f:
        pickle.dump(s, f)
    out = tmp_path / "pred_latest.parquet"
    export_pred_from_mlruns(tmp_path / "mlruns", out, trade_date="2020-01-02")
    assert out.exists()
    df = pd.read_parquet(out)
    filtered = filter_pred_for_universe(df, {"SH600000"}, trade_date="2020-01-02")
    assert list(filtered["instrument"]) == ["SH600000"]
