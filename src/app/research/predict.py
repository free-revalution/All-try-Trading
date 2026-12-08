"""Prediction frame helpers — bridge Qlib mlruns pred.pkl → parquet for daily-run."""

from __future__ import annotations

import pickle
from pathlib import Path

import pandas as pd

PRED_COLUMNS = ("datetime", "instrument", "score")


def validate_prediction_frame(df: pd.DataFrame) -> pd.DataFrame:
    missing = [c for c in PRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"PredictionFrame missing columns: {missing}")
    out = df.loc[:, list(PRED_COLUMNS)].copy()
    out["datetime"] = out["datetime"].astype(str).str.slice(0, 10)
    out["instrument"] = out["instrument"].astype(str)
    out["score"] = pd.to_numeric(out["score"], errors="coerce")
    return out.dropna(subset=["score"])


def save_pred_latest(df: pd.DataFrame, path: str | Path) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    validate_prediction_frame(df).to_parquet(out, index=False)
    return out


def load_pred_latest(path: str | Path) -> pd.DataFrame:
    df = pd.read_parquet(path)
    return validate_prediction_frame(df)


def _normalize_pred_obj(obj) -> pd.DataFrame:
    """Accept Qlib pred Series/DataFrame (often MultiIndex datetime,instrument)."""
    if isinstance(obj, pd.Series):
        df = obj.to_frame("score")
    elif isinstance(obj, pd.DataFrame):
        df = obj.copy()
        if "score" not in df.columns:
            # single column frame
            if df.shape[1] == 1:
                df = df.rename(columns={df.columns[0]: "score"})
            else:
                raise ValueError(f"pred frame missing score; columns={list(df.columns)}")
    else:
        raise TypeError(f"unsupported pred type: {type(obj)}")

    if isinstance(df.index, pd.MultiIndex):
        df = df.reset_index()
    else:
        df = df.reset_index(drop=False)

    # common qlib names
    rename = {}
    for c in df.columns:
        cl = str(c).lower()
        if cl in {"datetime", "date", "trade_date"} and "datetime" not in rename.values():
            rename[c] = "datetime"
        elif cl in {"instrument", "symbol", "code", "stock_code"} and "instrument" not in rename.values():
            rename[c] = "instrument"
        elif cl == "score":
            rename[c] = "score"
    df = df.rename(columns=rename)
    if "datetime" not in df.columns or "instrument" not in df.columns:
        raise ValueError(f"cannot normalize pred columns: {list(df.columns)}")
    return validate_prediction_frame(df)


def find_latest_pred_pkl(mlruns_dir: str | Path) -> Path | None:
    root = Path(mlruns_dir)
    if not root.exists():
        return None
    cands = sorted(root.rglob("pred.pkl"), key=lambda p: p.stat().st_mtime, reverse=True)
    return cands[0] if cands else None


def export_pred_from_mlruns(
    mlruns_dir: str | Path,
    out_path: str | Path,
    *,
    trade_date: str | None = None,
) -> Path:
    """Load newest mlruns**/pred.pkl and write PredictionFrame parquet."""
    pkl = find_latest_pred_pkl(mlruns_dir)
    if pkl is None:
        raise FileNotFoundError(f"no pred.pkl under {mlruns_dir}")
    with open(pkl, "rb") as f:
        obj = pickle.load(f)
    df = _normalize_pred_obj(obj)
    if trade_date:
        td = str(trade_date)[:10]
        sub = df[df["datetime"] == td]
        if sub.empty:
            # nearest prior date
            prior = df[df["datetime"] <= td]
            if prior.empty:
                raise ValueError(f"no pred rows on/before {td}")
            last = prior["datetime"].max()
            sub = df[df["datetime"] == last]
            print(f"export-pred: no rows on {td}, using {last}")
        df = sub
    out = save_pred_latest(df, out_path)
    print(f"export-pred: {pkl} -> {out} rows={len(df)}")
    return out


def filter_pred_for_universe(pred: pd.DataFrame, instruments: set[str], trade_date: str | None = None) -> pd.DataFrame:
    df = validate_prediction_frame(pred)
    if trade_date:
        td = str(trade_date)[:10]
        day = df[df["datetime"] == td]
        if day.empty:
            day = df[df["datetime"] == df["datetime"].max()]
        df = day
    if instruments:
        df = df[df["instrument"].isin(instruments)]
    return df.reset_index(drop=True)
