"""Phase 4 optional factor IC / quantile report via alphalens-reloaded.

Qlib SigAna/PortAna remains the primary analysis path. This module adds a
supplementary IC / quantile view when `alphalens-reloaded` is installed
(`pip install -e ".[alphalens]"`). Does not introduce zipline / ArcticDB / gs-quant.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Sequence

import pandas as pd

from app.research.predict import load_pred_latest, validate_prediction_frame


def pred_frame_to_factor(pred: pd.DataFrame) -> pd.Series:
    """Convert PredictionFrame (datetime, instrument, score) → MultiIndex factor Series."""
    df = validate_prediction_frame(pred)
    out = df.copy()
    out["datetime"] = pd.to_datetime(out["datetime"])
    out["instrument"] = out["instrument"].astype(str)
    s = out.set_index(["datetime", "instrument"])["score"].sort_index()
    s = s[~s.index.duplicated(keep="last")]
    s.name = "factor"
    return s


def prices_wide_from_qlib(
    provider_uri: Path | str,
    instruments: Sequence[str],
    start: str,
    end: str,
) -> pd.DataFrame:
    """Wide close-price frame (index=date, columns=instrument) from Qlib provider."""
    from app.research.qlib_init import init_qlib
    from qlib.data import D

    init_qlib(provider_uri)
    inst = [str(i) for i in instruments]
    df = D.features(inst, ["$close"], start_time=start, end_time=end, freq="day")
    if df is None or len(df) == 0:
        raise ValueError(f"no qlib closes for {start}..{end} ({len(inst)} instruments)")
    if not isinstance(df.index, pd.MultiIndex):
        raise ValueError("unexpected qlib features index (expected MultiIndex)")
    reset = df.reset_index()
    date_col = next(c for c in reset.columns if str(c).lower() in {"datetime", "date"})
    inst_col = next(c for c in reset.columns if str(c).lower() in {"instrument", "symbol"})
    val_cols = [c for c in reset.columns if c not in {date_col, inst_col}]
    if not val_cols:
        raise ValueError(f"no price column in qlib features: {list(reset.columns)}")
    wide = reset.pivot(index=date_col, columns=inst_col, values=val_cols[0])
    wide.index = pd.to_datetime(wide.index)
    wide = wide.sort_index()
    wide.columns = [str(c) for c in wide.columns]
    return wide


def _require_alphalens():
    from app.optional_path import ensure_optional_deps

    ensure_optional_deps()
    try:
        import alphalens  # noqa: F401
        from alphalens import performance, utils
    except ImportError as exc:
        raise ImportError(
            "alphalens-reloaded required for Phase 4. "
            "Install: pip install -e '.[alphalens]' "
            "(or: pip install --target _deps alphalens-reloaded)"
        ) from exc
    return utils, performance


def build_factor_data(
    factor: pd.Series,
    prices: pd.DataFrame,
    *,
    quantiles: int = 5,
    periods: Sequence[int] = (1, 5, 10),
    max_loss: float = 0.35,
) -> pd.DataFrame:
    """Wrap alphalens.utils.get_clean_factor_and_forward_returns."""
    utils, _ = _require_alphalens()
    # Align instruments present in both
    assets = sorted(set(factor.index.get_level_values(1).astype(str)) & set(map(str, prices.columns)))
    if len(assets) < 2:
        raise ValueError(f"need ≥2 overlapping assets; got {len(assets)}")
    fac = factor[factor.index.get_level_values(1).astype(str).isin(assets)].copy()
    fac.index = pd.MultiIndex.from_arrays(
        [pd.to_datetime(fac.index.get_level_values(0)), fac.index.get_level_values(1).astype(str)],
        names=["date", "asset"],
    )
    px = prices[assets].copy()
    px.columns = [str(c) for c in px.columns]
    return utils.get_clean_factor_and_forward_returns(
        fac,
        px,
        quantiles=quantiles,
        periods=tuple(periods),
        max_loss=max_loss,
    )


def summarize_factor_data(factor_data: pd.DataFrame) -> dict[str, Any]:
    """Numeric IC / quantile summary (no plots)."""
    _, performance = _require_alphalens()
    ic = performance.factor_information_coefficient(factor_data)
    mean_ic = {str(c): float(ic[c].mean()) for c in ic.columns}
    std_ic = {str(c): float(ic[c].std(ddof=0)) for c in ic.columns}
    ir = {
        str(c): (mean_ic[str(c)] / std_ic[str(c)]) if std_ic[str(c)] else float("nan")
        for c in ic.columns
    }
    mean_ret, _std_ret = performance.mean_return_by_quantile(factor_data, by_date=False, demeaned=True)
    # mean_ret: index=quantile, columns=forward periods
    quantile_means: dict[str, dict[str, float]] = {}
    for q, row in mean_ret.iterrows():
        quantile_means[str(q)] = {str(c): float(row[c]) for c in mean_ret.columns}

    return {
        "n_rows": int(len(factor_data)),
        "n_dates": int(factor_data.index.get_level_values(0).nunique()),
        "n_assets": int(factor_data.index.get_level_values(1).nunique()),
        "ic_mean": mean_ic,
        "ic_std": std_ic,
        "ic_ir": ir,
        "quantile_mean_return": quantile_means,
        "forward_periods": [str(c) for c in ic.columns],
    }


def write_markdown_report(summary: dict[str, Any], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Alphalens factor report (Phase 4)",
        "",
        "Supplementary to Qlib SigAna/PortAna. Not investment advice.",
        "",
        f"- rows: `{summary.get('n_rows')}`",
        f"- dates: `{summary.get('n_dates')}`",
        f"- assets: `{summary.get('n_assets')}`",
        "",
        "## IC mean / IR",
        "",
        "| period | IC mean | IC IR |",
        "| --- | ---: | ---: |",
    ]
    for p in summary.get("forward_periods", []):
        lines.append(
            f"| {p} | {summary['ic_mean'].get(p, float('nan')):.6f} | "
            f"{summary['ic_ir'].get(p, float('nan')):.4f} |"
        )
    lines += ["", "## Mean demeaned return by quantile", ""]
    qmap = summary.get("quantile_mean_return") or {}
    periods = summary.get("forward_periods") or []
    if qmap and periods:
        header = "| quantile | " + " | ".join(periods) + " |"
        sep = "| --- | " + " | ".join(["---:"] * len(periods)) + " |"
        lines += [header, sep]
        for q in sorted(qmap.keys(), key=lambda x: int(float(x)) if str(x).replace(".", "", 1).isdigit() else str(x)):
            vals = " | ".join(f"{qmap[q].get(p, float('nan')):.6f}" for p in periods)
            lines.append(f"| {q} | {vals} |")
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def run_alphalens_report(
    *,
    pred_path: Path | str,
    provider_uri: Path | str | None = None,
    prices: pd.DataFrame | None = None,
    out_dir: Path | str,
    quantiles: int = 5,
    periods: Sequence[int] = (1, 5, 10),
    max_assets: int = 80,
    price_buffer_days: int = 30,
) -> dict[str, Any]:
    """End-to-end: pred parquet → factor_data → JSON + Markdown under out_dir."""
    pred = load_pred_latest(pred_path)
    factor = pred_frame_to_factor(pred)
    # subsample assets for speed / memory
    all_assets = sorted(factor.index.get_level_values(1).unique().astype(str))
    assets = all_assets[: max(2, max_assets)]
    factor = factor[factor.index.get_level_values(1).isin(assets)]

    dates = pd.to_datetime(factor.index.get_level_values(0).unique()).sort_values()
    start = dates.min().strftime("%Y-%m-%d")
    end = (dates.max() + pd.Timedelta(days=price_buffer_days)).strftime("%Y-%m-%d")

    if prices is None:
        if provider_uri is None:
            raise ValueError("provider_uri or prices required")
        prices = prices_wide_from_qlib(provider_uri, assets, start, end)

    factor_data = build_factor_data(factor, prices, quantiles=quantiles, periods=periods)
    summary = summarize_factor_data(factor_data)
    summary["pred_path"] = str(pred_path)
    summary["start"] = start
    summary["end"] = end
    summary["assets_used"] = len(assets)

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / "alphalens_summary.json"
    md_path = out / "alphalens_report.md"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2, default=str)
    write_markdown_report(summary, md_path)
    summary["json_path"] = str(json_path)
    summary["markdown_path"] = str(md_path)
    return summary
