"""MVP daily scores from cached Baostock bars (momentum rank).

Not a substitute for LightGBM/Alpha158. Used until Qlib windows are refreshed.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from app.data_ingest.baostock_quotes import default_cache_dir, load_cached_bars
from app.research.predict import save_pred_latest, validate_prediction_frame


def momentum_scores_from_bars(
    bars: pd.DataFrame,
    trade_date: str,
    *,
    lookback: int = 20,
) -> pd.DataFrame:
    """Score = close / close_lookback - 1 on trade_date (CSI300 universe in bars)."""
    td = str(trade_date)[:10]
    if bars is None or bars.empty:
        return validate_prediction_frame(
            pd.DataFrame(columns=["datetime", "instrument", "score"])
        )

    df = bars.copy()
    df["trade_date"] = df["trade_date"].astype(str).str.slice(0, 10)
    df["instrument"] = df["instrument"].astype(str).str.upper()
    df["close"] = pd.to_numeric(df["close"], errors="coerce")
    df = df.dropna(subset=["close"])

    dates = sorted(df["trade_date"].unique())
    if td not in dates:
        prior = [d for d in dates if d <= td]
        if not prior:
            return validate_prediction_frame(
                pd.DataFrame(columns=["datetime", "instrument", "score"])
            )
        td = prior[-1]

    day = df[df["trade_date"] == td]
    rows: list[dict[str, Any]] = []
    for inst, g in df.groupby("instrument"):
        g = g.sort_values("trade_date")
        hist = g[g["trade_date"] <= td]
        if hist.empty:
            continue
        last = hist.iloc[-1]
        if str(last["trade_date"]) != td:
            continue
        if len(hist) <= lookback:
            # not enough history: use available return from first bar
            base = float(hist.iloc[0]["close"])
        else:
            base = float(hist.iloc[-(lookback + 1)]["close"])
        last_close = float(last["close"])
        if base <= 0 or last_close != last_close:
            continue
        score = last_close / base - 1.0
        rows.append({"datetime": td, "instrument": str(inst).upper(), "score": float(score)})

    if not rows:
        # fall back: rank by 1-day return on the day panel
        for _, row in day.iterrows():
            pre = row.get("pre_close")
            try:
                pre_f = float(pre) if pre == pre and pre not in {None, ""} else float(row["close"])
                close_f = float(row["close"])
            except (TypeError, ValueError):
                continue
            score = (close_f / pre_f - 1.0) if pre_f else 0.0
            rows.append(
                {
                    "datetime": td,
                    "instrument": str(row["instrument"]).upper(),
                    "score": score,
                }
            )

    return validate_prediction_frame(pd.DataFrame(rows))


def write_mvp_pred(
    *,
    cfg: dict[str, Any] | None = None,
    trade_date: str | None = None,
    lookback: int = 20,
    out_path: Path | str | None = None,
) -> dict[str, Any]:
    from app.config import load_app_config, resolve_path

    cfg = cfg or load_app_config()
    cache_dir = default_cache_dir(cfg)
    bars = load_cached_bars(cache_dir)
    if bars.empty:
        raise FileNotFoundError(
            f"no Baostock bars under {cache_dir}; run sync-quotes first"
        )

    td = trade_date
    if not td:
        td = str(bars["trade_date"].max())
    pred = momentum_scores_from_bars(bars, td, lookback=lookback)
    if pred.empty:
        raise RuntimeError(f"mvp scores empty for trade_date={td}")

    models_dir = resolve_path(cfg["paths"]["models_dir"])
    path = Path(out_path) if out_path else (models_dir / "pred_latest.parquet")
    save_pred_latest(pred, path)
    return {
        "ok": True,
        "trade_date": str(pred["datetime"].iloc[0]),
        "n_scores": int(len(pred)),
        "lookback": lookback,
        "pred_path": str(path),
        "method": "momentum",
    }
