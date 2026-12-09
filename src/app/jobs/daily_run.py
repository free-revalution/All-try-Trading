"""Daily paper loop orchestrator."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from app.broker.models import Position
from app.broker.paper_broker import PaperBroker
from app.broker.store import LedgerStore
from app.config import (
    REPO_ROOT,
    load_app_config,
    load_boards,
    load_etf_rules,
    load_fees,
    resolve_path,
)
from app.report.daily_report import render_daily_markdown, write_daily_report
from app.research.predict import filter_pred_for_universe, load_pred_latest, save_pred_latest
from app.strategy.topk_dropout import TopkDropout


def _today_shanghai() -> str:
    return date.today().isoformat()


def _load_meta_map(meta_dir: Path) -> dict[str, dict[str, Any]]:
    path = meta_dir / "instruments.parquet"
    if not path.exists():
        return {}
    df = pd.read_parquet(path)
    out: dict[str, dict[str, Any]] = {}
    for _, row in df.iterrows():
        out[str(row["instrument"])] = row.to_dict()
    return out


def _ensure_meta_for_quotes(
    instruments_meta: dict[str, dict[str, Any]], quotes: dict[str, dict[str, Any]]
) -> None:
    for inst in quotes:
        if inst.startswith(("SH51", "SH15", "SZ15", "SZ51")) or inst in {"SH510300"}:
            instruments_meta[inst] = {
                "instrument": inst,
                "board": "etf",
                "is_etf": True,
                "etf_subtype": "equity",
                "is_st": False,
            }
        else:
            instruments_meta.setdefault(
                inst,
                {
                    "instrument": inst,
                    "board": "main",
                    "is_etf": False,
                    "etf_subtype": None,
                    "is_st": False,
                },
            )


def _quotes_from_fixture(path: Path, trade_date: str) -> dict[str, dict[str, Any]]:
    df = pd.read_csv(path)
    df = df[df["trade_date"].astype(str) == trade_date]
    quotes: dict[str, dict[str, Any]] = {}
    for _, row in df.iterrows():
        quotes[str(row["instrument"])] = {
            "close": float(row["close"]),
            "pre_close": float(row["pre_close"]),
            "open": float(row.get("open", row["close"])),
            "suspended": bool(row.get("suspended", 0)),
        }
    return quotes


def _synthetic_pred(quotes: dict[str, dict[str, Any]], trade_date: str) -> pd.DataFrame:
    rows = []
    for i, (inst, q) in enumerate(quotes.items()):
        pre = float(q.get("pre_close") or q["close"])
        score = (float(q["close"]) / pre - 1.0) if pre else 0.0
        rows.append(
            {
                "datetime": trade_date,
                "instrument": inst,
                "score": score + (len(quotes) - i) * 1e-6,
            }
        )
    return pd.DataFrame(rows)


def _next_from_calendar(provider_uri: Path):
    def fallback(d: str):
        dt = datetime.strptime(str(d)[:10], "%Y-%m-%d").date()
        return datetime.fromordinal(dt.toordinal() + 1).date().isoformat()

    try:
        from app.research.qlib_init import init_qlib
        from qlib.data import D

        init_qlib(provider_uri)
        cal = [str(x)[:10] for x in D.calendar(start_time="2008-01-01", end_time="2030-12-31")]
        idx = {d: i for i, d in enumerate(cal)}

        def nxt(d: str):
            key = str(d)[:10]
            i = idx.get(key)
            if i is None or i + 1 >= len(cal):
                return fallback(key)
            return cal[i + 1]

        return nxt
    except Exception:
        return fallback


def _load_quotes(
    *,
    trade_date: str,
    provider: Path,
    market: str,
    smoke: bool,
    cfg: dict[str, Any] | None = None,
) -> tuple[str, dict[str, dict[str, Any]], str]:
    """Returns (trade_date, quotes, source_tag)."""
    fixture = REPO_ROOT / "tests" / "fixtures" / "tiny_quotes.csv"
    primary = str((cfg or {}).get("data_source", {}).get("primary") or "community_pack")

    if smoke:
        df = pd.read_csv(fixture)
        dates = sorted(df["trade_date"].astype(str).unique())
        if trade_date not in dates:
            trade_date = dates[0]
        return trade_date, _quotes_from_fixture(fixture, trade_date), "fixture"

    def _try_baostock(td: str) -> tuple[str, dict[str, dict[str, Any]], str] | None:
        try:
            from app.data_ingest.baostock_quotes import (
                default_cache_dir,
                latest_trade_date_in_cache,
                quotes_from_baostock_cache,
            )

            cache_dir = default_cache_dir(cfg)
            q = quotes_from_baostock_cache(cache_dir, td)
            if not q:
                latest = latest_trade_date_in_cache(cache_dir)
                if latest and latest != td:
                    print(f"baostock cache miss for {td}; trying latest={latest}")
                    q = quotes_from_baostock_cache(cache_dir, latest)
                    td = latest
            if q:
                return td, q, "baostock"
        except Exception as exc:
            print(f"baostock quotes unavailable ({exc}); falling back")
        return None

    # Prefer configured primary when baostock
    if primary == "baostock":
        hit = _try_baostock(trade_date)
        if hit:
            return hit

    # Prefer Qlib provider
    try:
        from app.data_ingest.qlib_quotes import quotes_from_qlib

        q = quotes_from_qlib(provider, trade_date, market=market)
        if q:
            return trade_date, q, "qlib"
    except Exception as exc:
        print(f"qlib quotes unavailable ({exc}); falling back")

    if primary != "baostock":
        hit = _try_baostock(trade_date)
        if hit:
            return hit

    if fixture.exists():
        df = pd.read_csv(fixture)
        dates = sorted(df["trade_date"].astype(str).unique())
        if trade_date not in dates:
            # use last fixture date rather than fail hard
            trade_date = dates[-1]
            print(f"fixture fallback trade_date={trade_date}")
        quotes = _quotes_from_fixture(fixture, trade_date)
        if quotes:
            return trade_date, quotes, "fixture"

    raise RuntimeError(f"No quotes for {trade_date}")


def run_daily(
    *,
    trade_date: str | None = None,
    smoke: bool = False,
    cfg: dict[str, Any] | None = None,
) -> Path:
    cfg = cfg or load_app_config()
    trade_date = trade_date or _today_shanghai()
    paths = cfg["paths"]
    meta_dir = resolve_path(paths["meta_dir"])
    artifacts_dir = resolve_path(paths["artifacts_dir"])
    ledger_db = resolve_path(paths["ledger_db"])
    models_dir = resolve_path(paths["models_dir"])
    provider = resolve_path(paths["qlib_provider_uri"])
    market = str(cfg.get("universe", {}).get("market", "csi300"))

    fees = load_fees()
    boards = load_boards()
    etf_rules = load_etf_rules()
    init_cash = float(cfg["paper"]["init_cash"])
    account_id = str(cfg["paper"].get("account_id", "default"))

    store = LedgerStore(ledger_db)
    broker = PaperBroker(
        init_cash,
        account_id=account_id,
        fees_cfg=fees,
        boards_cfg=boards,
        etf_rules=etf_rules,
        store=store,
        deal_price=cfg["paper"].get("deal_price", "close"),
        next_session_resolver=_next_from_calendar(provider),
    )

    instruments_meta = _load_meta_map(meta_dir)
    trade_date, quotes, quote_src = _load_quotes(
        trade_date=trade_date,
        provider=provider,
        market=market,
        smoke=smoke,
        cfg=cfg,
    )
    _ensure_meta_for_quotes(instruments_meta, quotes)

    latest = store.latest_cash(account_id)
    if latest and latest["trade_date"] != trade_date:
        rows = store._conn.execute(
            """
            SELECT instrument, qty_total, qty_sellable, avg_cost FROM positions
            WHERE account_id=? AND trade_date=?
            """,
            (account_id, latest["trade_date"]),
        ).fetchall()
        held = [r["instrument"] for r in rows if int(r["qty_total"]) > 0]
        overlap = [h for h in held if h in quotes]
        # A later session whose quotes share no names with the open book must
        # not start from init_cash and write a newer cash row: latest_cash()
        # orders by trade_date, so that empty day hides the real portfolio
        # while old fills still show up in snapshots.
        if held and not overlap:
            store.close()
            raise RuntimeError(
                "ledger continuity refused: open positions "
                f"{held[:8]}{'...' if len(held) > 8 else ''} from {latest['trade_date']} "
                f"have no quotes on {trade_date} ({quote_src}). "
                "Refusing to open a fresh book on this date. "
                "Pass a date in the same universe, or reset-ledger --yes first."
            )
        else:
            broker.cash_available = float(latest["cash_available"])
            for r in rows:
                broker.positions[r["instrument"]] = Position(
                    r["instrument"], int(r["qty_total"]), int(r["qty_sellable"]), float(r["avg_cost"])
                )

    pred_path = models_dir / "pred_latest.parquet"
    if smoke:
        pred = _synthetic_pred(quotes, trade_date)
        save_pred_latest(pred, pred_path)
    else:
        if not pred_path.exists():
            # try auto-export from mlruns once
            try:
                from app.research.predict import export_pred_from_mlruns

                export_pred_from_mlruns(REPO_ROOT / "mlruns", pred_path, trade_date=trade_date)
            except Exception as exc:
                print(f"auto export-pred skipped: {exc}")
        if pred_path.exists():
            pred = filter_pred_for_universe(
                load_pred_latest(pred_path), set(quotes.keys()), trade_date=trade_date
            )
            if pred.empty:
                print("pred empty after universe filter; using synthetic scores")
                pred = _synthetic_pred(quotes, trade_date)
        else:
            print("no pred_latest.parquet; using synthetic scores")
            pred = _synthetic_pred(quotes, trade_date)
            save_pred_latest(pred, pred_path)

    prices = {k: float(v["close"]) for k, v in quotes.items() if v.get("close") == v.get("close")}
    topk = (
        min(50, max(1, len(prices)))
        if quote_src in {"qlib", "baostock"}
        else min(5, max(1, len(prices)))
    )
    strategy = TopkDropout(topk=topk, n_drop=max(1, topk // 10), lot_size=100)
    intents = strategy.generate(pred, broker.positions, broker.cash_available, prices=prices)

    prev_nav = float(latest["nav"]) if latest else init_cash
    result = broker.step(trade_date, intents, quotes, instruments_meta)

    md = render_daily_markdown(
        trade_date=trade_date,
        account_id=account_id,
        init_cash=init_cash,
        result=result,
        benchmark=cfg["universe"].get("benchmark", "SH000300"),
        prev_nav=prev_nav,
    )
    payload = {
        "trade_date": trade_date,
        "quote_source": quote_src,
        "cash": result.cash,
        "nav": result.nav,
        "n_intents": len(intents),
        "fills": [f.__dict__ for f in result.fills],
        "rejects": result.rejects,
        "positions": {
            k: {"qty_total": v.qty_total, "qty_sellable": v.qty_sellable, "avg_cost": v.avg_cost}
            for k, v in result.positions.items()
        },
    }
    path = write_daily_report(artifacts_dir, trade_date, md, payload)
    print(
        f"daily-run ok trade_date={trade_date} quotes={quote_src} "
        f"nav={result.nav:.4f} fills={len(result.fills)} report={path}"
    )
    store.close()
    return path
