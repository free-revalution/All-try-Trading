"""Baostock daily bars → local cache → PaperBroker quotes.

Research paper only. Day bars are typically available after ~17:30 China time.
No API token required for the public SDK.
"""

from __future__ import annotations

import os
import socket
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable

import pandas as pd

from app.config import REPO_ROOT, load_app_config, resolve_path

BARS_COLUMNS = (
    "trade_date",
    "instrument",
    "open",
    "high",
    "low",
    "close",
    "pre_close",
    "volume",
    "amount",
    "tradestatus",
)

_PROXY_ENV_KEYS = (
    "http_proxy",
    "https_proxy",
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "ALL_PROXY",
    "all_proxy",
)


def prepare_baostock_network(*, timeout_sec: float | None = None) -> dict[str, Any]:
    """Drop process proxies and set a socket timeout before talking to Baostock.

    Clash/TUN often maps hosts to 198.18.0.0/16. Leaving HTTP(S)_PROXY set (or a
    broken TUN rule) makes the Baostock client spin in CLOSE-WAIT with no output.
    """
    cleared = [k for k in _PROXY_ENV_KEYS if os.environ.pop(k, None) is not None]
    extra = "baostock.com,.baostock.com,www.baostock.com"
    existing = os.environ.get("NO_PROXY") or os.environ.get("no_proxy") or ""
    merged = ",".join(x for x in [existing.strip(","), extra] if x)
    os.environ["NO_PROXY"] = merged
    os.environ["no_proxy"] = merged
    if timeout_sec is None:
        timeout_sec = float(os.environ.get("BAOSTOCK_SOCKET_TIMEOUT", "30"))
    socket.setdefaulttimeout(float(timeout_sec))
    info = {
        "cleared_proxy_env": cleared,
        "socket_timeout": float(timeout_sec),
        "no_proxy": merged,
    }
    print(
        f"baostock network: timeout={timeout_sec}s cleared_proxy={cleared or '[]'}",
        flush=True,
    )
    return info


def to_baostock_code(instrument: str) -> str:
    raw = str(instrument).strip().upper()
    if raw.startswith(("SH", "SZ", "BJ")) and len(raw) >= 8:
        ex = raw[:2].lower()
        return f"{ex}.{raw[2:]}"
    if raw.startswith("6") or raw.startswith("5"):
        return f"sh.{raw}"
    if raw.startswith(("0", "1", "3")):
        return f"sz.{raw}"
    raise ValueError(f"cannot map instrument to baostock code: {instrument}")


def from_baostock_code(code: str) -> str:
    c = str(code).strip().lower()
    if "." not in c:
        raise ValueError(f"bad baostock code: {code}")
    ex, num = c.split(".", 1)
    return f"{ex.upper()}{num}"


def default_cache_dir(cfg: dict[str, Any] | None = None) -> Path:
    cfg = cfg or load_app_config()
    paths = cfg.get("paths") or {}
    raw = paths.get("market_cache_dir") or "data/market/baostock"
    return resolve_path(raw)


def bars_parquet_path(cache_dir: Path | str) -> Path:
    return Path(cache_dir) / "bars.parquet"


def universe_path(cache_dir: Path | str) -> Path:
    return Path(cache_dir) / "universe.txt"


def _empty_bars() -> pd.DataFrame:
    return pd.DataFrame(columns=list(BARS_COLUMNS))


def load_cached_bars(cache_dir: Path | str) -> pd.DataFrame:
    path = bars_parquet_path(cache_dir)
    if not path.exists():
        return _empty_bars()
    df = pd.read_parquet(path)
    for col in BARS_COLUMNS:
        if col not in df.columns:
            df[col] = pd.NA
    df["trade_date"] = df["trade_date"].astype(str).str.slice(0, 10)
    df["instrument"] = df["instrument"].astype(str).str.upper()
    return df.loc[:, list(BARS_COLUMNS)]


def save_cached_bars(df: pd.DataFrame, cache_dir: Path | str) -> Path:
    out = bars_parquet_path(cache_dir)
    out.parent.mkdir(parents=True, exist_ok=True)
    clean = df.loc[:, list(BARS_COLUMNS)].copy()
    clean["trade_date"] = clean["trade_date"].astype(str).str.slice(0, 10)
    clean["instrument"] = clean["instrument"].astype(str).str.upper()
    clean = clean.drop_duplicates(subset=["trade_date", "instrument"], keep="last")
    clean = clean.sort_values(["trade_date", "instrument"]).reset_index(drop=True)
    clean.to_parquet(out, index=False)
    return out


def latest_trade_date_in_cache(cache_dir: Path | str) -> str | None:
    df = load_cached_bars(cache_dir)
    if df.empty:
        return None
    return str(df["trade_date"].max())


def quotes_from_baostock_cache(
    cache_dir: Path | str,
    trade_date: str,
) -> dict[str, dict[str, Any]]:
    """Return {instrument: {close, pre_close, open, suspended}} for one session."""
    td = str(trade_date)[:10]
    df = load_cached_bars(cache_dir)
    if df.empty:
        return {}
    day = df[df["trade_date"] == td]
    quotes: dict[str, dict[str, Any]] = {}
    for _, row in day.iterrows():
        inst = str(row["instrument"]).upper()
        try:
            close_f = float(row["close"])
            open_f = float(row["open"]) if pd.notna(row["open"]) else close_f
            pre_f = float(row["pre_close"]) if pd.notna(row["pre_close"]) else close_f
        except (TypeError, ValueError):
            continue
        if close_f != close_f:
            continue
        suspended = False
        try:
            status = row.get("tradestatus")
            if status is not None and str(status) not in {"", "nan", "1", "1.0"}:
                suspended = True
        except Exception:
            suspended = False
        if float(row.get("volume") or 0) == 0 and open_f == close_f == pre_f:
            suspended = True
        quotes[inst] = {
            "close": close_f,
            "pre_close": pre_f,
            "open": open_f,
            "suspended": suspended,
        }
    return quotes


def fetch_hs300_instruments(
    *,
    day: str | None = None,
    login_fn: Callable[[], Any] | None = None,
    logout_fn: Callable[[], Any] | None = None,
    query_fn: Callable[..., Any] | None = None,
) -> list[str]:
    """Return Qlib-style codes for CSI300 (沪深300)."""
    using_real_sdk = login_fn is None or logout_fn is None or query_fn is None
    if using_real_sdk:
        prepare_baostock_network()
        import baostock as bs

        login_fn = login_fn or bs.login
        logout_fn = logout_fn or bs.logout
        query_fn = query_fn or bs.query_hs300_stocks

    login = login_fn
    logout = logout_fn
    query = query_fn

    print("baostock: login for hs300 universe...", flush=True)
    try:
        lg = login()
    except (TimeoutError, OSError, socket.timeout) as exc:
        raise RuntimeError(
            "baostock login timed out/failed. If you see 198.18.x.x, disable proxy/TUN "
            "for baostock.com or unset HTTP(S)_PROXY and retry."
        ) from exc
    if getattr(lg, "error_code", "0") not in {"0", 0, None}:
        raise RuntimeError(f"baostock login failed: {getattr(lg, 'error_msg', lg)}")
    try:
        # baostock.query_hs300_stocks(date="") — parameter name is date, not day
        kwargs = {}
        if day:
            kwargs["date"] = str(day)[:10]
        try:
            rs = query(**kwargs) if kwargs else query()
        except TypeError:
            # older stubs / mocks may not accept date=
            rs = query()
        if getattr(rs, "error_code", "0") not in {"0", 0, None}:
            raise RuntimeError(f"baostock hs300 failed: {getattr(rs, 'error_msg', rs)}")
        codes: list[str] = []
        while getattr(rs, "error_code", "0") in {"0", 0} and rs.next():
            row = rs.get_row_data()
            # fields typically: updateDate, code, code_name
            fields = list(getattr(rs, "fields", []) or [])
            if "code" in fields:
                code = row[fields.index("code")]
            else:
                code = row[1] if len(row) > 1 else row[0]
            codes.append(from_baostock_code(str(code)))
        print(f"baostock: hs300 instruments={len(codes)}", flush=True)
        return sorted(set(codes))
    finally:
        logout()


def _query_one_history(
    bs_code: str,
    fields: str,
    start_date: str,
    end_date: str,
    *,
    query_fn: Callable[..., Any],
) -> list[dict[str, Any]]:
    rs = query_fn(
        bs_code,
        fields,
        start_date=start_date,
        end_date=end_date,
        frequency="d",
        adjustflag="3",
    )
    if getattr(rs, "error_code", "0") not in {"0", 0, None}:
        return []
    fields_list = list(getattr(rs, "fields", []) or [])
    rows: list[dict[str, Any]] = []
    while getattr(rs, "error_code", "0") in {"0", 0} and rs.next():
        raw = rs.get_row_data()
        item = {fields_list[i]: raw[i] for i in range(min(len(fields_list), len(raw)))}
        rows.append(item)
    return rows


def fetch_bars_for_instruments(
    instruments: list[str],
    *,
    start_date: str,
    end_date: str,
    login_fn: Callable[[], Any] | None = None,
    logout_fn: Callable[[], Any] | None = None,
    query_fn: Callable[..., Any] | None = None,
) -> pd.DataFrame:
    """Pull unadjusted daily bars for instruments (Qlib-style codes)."""
    using_real_sdk = login_fn is None or logout_fn is None or query_fn is None
    if using_real_sdk:
        prepare_baostock_network()
        import baostock as bs

        login_fn = login_fn or bs.login
        logout_fn = logout_fn or bs.logout
        query_fn = query_fn or bs.query_history_k_data_plus

    login = login_fn
    logout = logout_fn
    query = query_fn
    fields = "date,code,open,high,low,close,preclose,volume,amount,tradestatus"

    print(
        f"baostock: login for bars n={len(instruments)} {start_date}→{end_date}",
        flush=True,
    )
    try:
        lg = login()
    except (TimeoutError, OSError, socket.timeout) as exc:
        raise RuntimeError(
            "baostock login timed out/failed while fetching bars. "
            "Check proxy/TUN (198.18.x.x) and allow DIRECT to baostock.com."
        ) from exc
    if getattr(lg, "error_code", "0") not in {"0", 0, None}:
        raise RuntimeError(f"baostock login failed: {getattr(lg, 'error_msg', lg)}")

    rows: list[dict[str, Any]] = []
    n = len(instruments)
    try:
        for i, inst in enumerate(instruments, 1):
            if i == 1 or i % 10 == 0 or i == n:
                print(f"baostock bars {i}/{n} {inst}", flush=True)
            bs_code = to_baostock_code(inst)
            try:
                items = _query_one_history(
                    bs_code, fields, start_date, end_date, query_fn=query
                )
            except (TimeoutError, OSError, socket.timeout) as exc:
                raise RuntimeError(
                    f"baostock timeout on {inst} ({i}/{n}). "
                    "Peer may be 198.18.x.x via proxy/TUN; use DIRECT for baostock.com."
                ) from exc
            for item in items:
                try:
                    close = float(item.get("close") or "nan")
                except ValueError:
                    continue
                if close != close:
                    continue

                def _f(key: str, default: float | None = None, _item: dict[str, Any] = item) -> float | None:
                    raw = _item.get(key, "")
                    if raw in {"", None}:
                        return default
                    try:
                        return float(raw)
                    except ValueError:
                        return default

                rows.append(
                    {
                        "trade_date": str(item.get("date", ""))[:10],
                        "instrument": from_baostock_code(str(item.get("code", bs_code))),
                        "open": _f("open", close),
                        "high": _f("high", close),
                        "low": _f("low", close),
                        "close": close,
                        "pre_close": _f("preclose", close),
                        "volume": _f("volume", 0.0) or 0.0,
                        "amount": _f("amount", 0.0) or 0.0,
                        "tradestatus": str(item.get("tradestatus", "1") or "1"),
                    }
                )
    finally:
        logout()

    if not rows:
        return _empty_bars()
    return pd.DataFrame(rows, columns=list(BARS_COLUMNS))


def sync_baostock_daily(
    *,
    cfg: dict[str, Any] | None = None,
    days_back: int = 60,
    end_date: str | None = None,
    instruments: list[str] | None = None,
    login_fn: Callable[[], Any] | None = None,
    logout_fn: Callable[[], Any] | None = None,
    query_fn: Callable[..., Any] | None = None,
    hs300_fn: Callable[..., list[str]] | None = None,
) -> dict[str, Any]:
    """Refresh local Baostock cache for CSI300 (+ optional ETF whitelist)."""
    cfg = cfg or load_app_config()
    cache_dir = default_cache_dir(cfg)
    cache_dir.mkdir(parents=True, exist_ok=True)

    end = str(end_date or date.today().isoformat())[:10]
    start = (datetime.strptime(end, "%Y-%m-%d").date() - timedelta(days=max(days_back, 5))).isoformat()

    etf_wl = list((cfg.get("universe") or {}).get("etf_whitelist") or [])
    if instruments is None:
        fetcher = hs300_fn or fetch_hs300_instruments
        try:
            instruments = fetcher(day=end, login_fn=login_fn, logout_fn=logout_fn)
        except TypeError:
            instruments = fetcher(day=end)
        except Exception as exc:
            # fall back to previous universe file
            up = universe_path(cache_dir)
            if up.exists():
                instruments = [ln.strip() for ln in up.read_text(encoding="utf-8").splitlines() if ln.strip()]
                print(f"hs300 fetch failed ({exc}); using cached universe n={len(instruments)}")
            else:
                raise
    instruments = sorted(set(list(instruments) + [str(x).upper() for x in etf_wl]))
    max_n = os.environ.get("BAOSTOCK_MAX_INSTRUMENTS", "").strip()
    if max_n.isdigit() and int(max_n) > 0:
        instruments = instruments[: int(max_n)]
        print(f"baostock: BAOSTOCK_MAX_INSTRUMENTS={max_n} → n={len(instruments)}", flush=True)
    universe_path(cache_dir).write_text("\n".join(instruments) + "\n", encoding="utf-8")

    new_bars = fetch_bars_for_instruments(
        instruments,
        start_date=start,
        end_date=end,
        login_fn=login_fn,
        logout_fn=logout_fn,
        query_fn=query_fn,
    )
    old = load_cached_bars(cache_dir)
    merged = pd.concat([old, new_bars], ignore_index=True) if not old.empty else new_bars
    path = save_cached_bars(merged, cache_dir)
    latest = latest_trade_date_in_cache(cache_dir)
    return {
        "ok": True,
        "cache_dir": str(cache_dir),
        "bars_path": str(path),
        "n_instruments": len(instruments),
        "n_new_rows": int(len(new_bars)),
        "n_rows": int(len(load_cached_bars(cache_dir))),
        "start_date": start,
        "end_date": end,
        "latest_trade_date": latest,
        "source": "baostock",
        "repo_root": str(REPO_ROOT),
    }
