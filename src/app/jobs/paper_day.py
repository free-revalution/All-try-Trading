"""Rolling paper day pipeline: sync Baostock → MVP scores → daily-run → snapshot."""

from __future__ import annotations

from typing import Any

from app.config import load_app_config, resolve_path
from app.data_ingest.baostock_quotes import (
    default_cache_dir,
    latest_trade_date_in_cache,
    sync_baostock_daily,
)
from app.jobs.daily_run import run_daily
from app.jobs.snapshot import collect_snapshot, reset_ledger
from app.research.mvp_scores import write_mvp_pred


def sync_quotes(
    *,
    cfg: dict[str, Any] | None = None,
    days_back: int = 60,
    end_date: str | None = None,
    **sync_kwargs: Any,
) -> dict[str, Any]:
    cfg = cfg or load_app_config()
    return sync_baostock_daily(
        cfg=cfg, days_back=days_back, end_date=end_date, **sync_kwargs
    )


def run_paper_day(
    *,
    trade_date: str | None = None,
    cfg: dict[str, Any] | None = None,
    days_back: int = 60,
    lookback: int = 20,
    skip_sync: bool = False,
    smoke: bool = False,
    render_brief: bool = False,
    sync_kwargs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """One paper session on Baostock (or smoke). Does not reset the ledger."""
    cfg = cfg or load_app_config()
    if bool(cfg.get("app", {}).get("live_trading", False)):
        raise RuntimeError("live_trading must be false")

    sync_info: dict[str, Any] | None = None
    if smoke:
        report = run_daily(trade_date=trade_date, smoke=True, cfg=cfg)
        snap = collect_snapshot()
        return {
            "ok": True,
            "mode": "smoke",
            "report": str(report),
            "snapshot": {
                "trade_date": snap.get("trade_date"),
                "cash": snap.get("cash"),
                "nav": snap.get("nav"),
                "n_positions": len(snap.get("positions") or []),
            },
        }

    if not skip_sync:
        sync_info = sync_quotes(
            cfg=cfg, days_back=days_back, end_date=trade_date, **(sync_kwargs or {})
        )

    cache_dir = default_cache_dir(cfg)
    td = trade_date or latest_trade_date_in_cache(cache_dir)
    if not td:
        raise RuntimeError("no trade_date in Baostock cache; sync-quotes first")

    score_info = write_mvp_pred(cfg=cfg, trade_date=td, lookback=lookback)
    report = run_daily(trade_date=td, smoke=False, cfg=cfg)
    snap = collect_snapshot()
    brief_info = None
    if render_brief:
        from app.report.visual_brief import render_visual_brief

        brief_info = render_visual_brief()

    return {
        "ok": True,
        "mode": "baostock",
        "trade_date": td,
        "sync": sync_info,
        "score": score_info,
        "report": str(report),
        "brief": brief_info,
        "snapshot": {
            "trade_date": snap.get("trade_date"),
            "cash": snap.get("cash"),
            "nav": snap.get("nav"),
            "n_positions": len(snap.get("positions") or []),
            "live_trading": snap.get("live_trading"),
        },
        "ledger_db": str(resolve_path(cfg["paths"]["ledger_db"])),
    }


def open_new_book(
    *,
    yes: bool,
    cfg: dict[str, Any] | None = None,
    trade_date: str | None = None,
    days_back: int = 60,
    lookback: int = 20,
    skip_sync: bool = False,
    sync_kwargs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Sync Baostock first (unless skip_sync), then reset ledger, then first paper day.

    Requires yes=True. Sync must succeed before the old ledger is deleted, so a
    hung Baostock pull cannot leave the account with neither cache nor book.

    Use skip_sync=True when bars were seeded from another machine (Grok Bot
    egress often cannot open Baostock TCP :10030).
    """
    if not yes:
        raise ValueError("refusing to open a new book without --yes")

    cfg = cfg or load_app_config()
    sync_info: dict[str, Any] | None = None
    cache_dir = default_cache_dir(cfg)

    if skip_sync:
        latest = trade_date or latest_trade_date_in_cache(cache_dir)
        if not latest:
            raise RuntimeError(
                "skip_sync set but no bars in cache; seed data/market/baostock first"
            )
        print(f"open-book: skip_sync using cached latest={latest}", flush=True)
        sync_info = {
            "ok": True,
            "skipped": True,
            "latest_trade_date": latest,
            "cache_dir": str(cache_dir),
        }
    else:
        print("open-book: syncing Baostock before any ledger reset...", flush=True)
        sync_info = sync_quotes(
            cfg=cfg,
            days_back=days_back,
            end_date=trade_date,
            **(sync_kwargs or {}),
        )
        latest = sync_info.get("latest_trade_date")
        if not latest:
            raise RuntimeError(
                "Baostock sync produced no trade_date; refusing to reset ledger. "
                "If this host cannot reach baostock.com:10030, sync elsewhere and "
                "re-run with --skip-sync."
            )
        if int(sync_info.get("n_new_rows") or 0) <= 0 and not latest_trade_date_in_cache(
            cache_dir
        ):
            raise RuntimeError("Baostock sync returned empty bars; refusing to reset ledger")

    print(
        f"open-book: sync ok latest={latest}; resetting ledger then first daily-run...",
        flush=True,
    )
    reset_info = reset_ledger(yes=True)
    day = run_paper_day(
        trade_date=trade_date or str(latest),
        cfg=cfg,
        days_back=days_back,
        lookback=lookback,
        skip_sync=True,
        smoke=False,
        sync_kwargs=sync_kwargs,
    )
    return {
        "ok": True,
        "sync": sync_info,
        "reset": reset_info,
        "first_day": day,
        "note": "Synced (or used seed cache), then reset; new paper book opened",
    }
