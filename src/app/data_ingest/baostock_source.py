"""Baostock data source — daily bars via public SDK (no token)."""

from app.data_ingest.baostock_quotes import (
    fetch_bars_for_instruments,
    fetch_hs300_instruments,
    quotes_from_baostock_cache,
    sync_baostock_daily,
)

__all__ = [
    "fetch_bars_for_instruments",
    "fetch_hs300_instruments",
    "quotes_from_baostock_cache",
    "sync_baostock_daily",
]
