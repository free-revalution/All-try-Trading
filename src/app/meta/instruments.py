"""Instrument meta helpers — derive board tags from Qlib-style codes."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

INSTRUMENT_COLUMNS = [
    "instrument",
    "exchange",
    "board",
    "is_st",
    "is_etf",
    "etf_subtype",
    "lot_size",
    "min_shares",
    "status",
    "list_date",
]


def infer_exchange(code: str) -> str:
    c = code.upper()
    if c.startswith("SH") or c.startswith("6") or c.startswith("5"):
        return "SSE"
    if c.startswith("SZ") or c.startswith(("0", "1", "3")):
        return "SZSE"
    if c.startswith("BJ") or c.startswith(("8", "4")):
        return "BSE"
    return "SSE"


def infer_board(code: str) -> str:
    """Heuristic board tag from numeric code (Qlib SH/SZ prefix stripped)."""
    raw = code.upper()
    num = raw[2:] if raw[:2] in {"SH", "SZ", "BJ"} else raw
    if num.startswith(("51", "15", "56", "58", "159", "510", "511", "512", "513", "588")):
        return "etf"
    if num.startswith("688"):
        return "star"
    if num.startswith(("300", "301")):
        return "chinext"
    if num.startswith(("8", "4")) and not num.startswith(("51", "15")):
        return "bse"
    return "main"


def is_etf_code(code: str) -> bool:
    return infer_board(code) == "etf"


def build_instruments_frame(codes: list[str]) -> pd.DataFrame:
    rows = []
    for code in codes:
        board = infer_board(code)
        etf = board == "etf"
        if board == "star":
            lot, vmin = 1, 200
        elif board == "bse":
            lot, vmin = 1, 100
        else:
            lot, vmin = 100, 100
        rows.append(
            {
                "instrument": code.upper(),
                "exchange": infer_exchange(code),
                "board": board,
                "is_st": False,
                "is_etf": etf,
                "etf_subtype": "equity" if etf else None,
                "lot_size": lot,
                "min_shares": vmin,
                "status": "active",
                "list_date": None,
            }
        )
    return pd.DataFrame(rows, columns=INSTRUMENT_COLUMNS)


def write_instruments_parquet(df: pd.DataFrame, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)
    return path


def bootstrap_meta_from_qlib_instruments(provider_uri: Path, meta_dir: Path) -> Path:
    """Read Qlib instruments/*.txt if present and write meta/instruments.parquet."""
    inst_dir = provider_uri / "instruments"
    codes: list[str] = []
    if inst_dir.is_dir():
        for f in sorted(inst_dir.glob("*.txt")):
            for line in f.read_text(encoding="utf-8", errors="ignore").splitlines():
                parts = line.strip().split()
                if parts:
                    codes.append(parts[0])
    codes = sorted(set(codes))
    df = build_instruments_frame(codes)
    return write_instruments_parquet(df, meta_dir / "instruments.parquet")
