"""Trading rules: T+1, limit up/down, lot size, suspension (YAML-driven)."""

from __future__ import annotations

from typing import Any, Literal


RejectCode = Literal[
    "SUSPENDED_OR_NO_QUOTE",
    "LIMIT_UP",
    "LIMIT_DOWN",
    "LOT_SIZE",
    "INSUFFICIENT_SELLABLE",
    "INSUFFICIENT_CASH",
    "NO_SHORT",
    "BOARD_DISABLED",
]


def board_cfg(boards: dict[str, Any], board: str) -> dict[str, Any]:
    return dict((boards.get("boards") or {}).get(board) or {})


def limit_pct_for(boards: dict[str, Any], board: str, is_st: bool) -> float:
    cfg = board_cfg(boards, board)
    if is_st and "limit_pct_st" in cfg:
        return float(cfg["limit_pct_st"])
    return float(cfg.get("limit_pct", 0.10))


def is_limit_up(close: float, pre_close: float, limit_pct: float, eps: float) -> bool:
    if pre_close <= 0 or close != close:  # NaN
        return False
    return (close / pre_close - 1.0) >= (limit_pct - eps)


def is_limit_down(close: float, pre_close: float, limit_pct: float, eps: float) -> bool:
    if pre_close <= 0 or close != close:
        return False
    return (close / pre_close - 1.0) <= (-limit_pct + eps)


def lot_ok(*, side: str, qty: int, board: str, boards: dict[str, Any], qty_sellable: int = 0) -> bool:
    """Validate buy lot / min shares; sell odd-lot must be all-or-nothing when below min."""
    cfg = board_cfg(boards, board)
    min_shares = int(cfg.get("min_shares", 100))
    incr = int(cfg.get("qty_increment", 100))
    if qty <= 0:
        return False
    if side == "buy":
        if qty < min_shares:
            return False
        return (qty - min_shares) % incr == 0 if incr > 0 else True
    # sell
    if qty > qty_sellable:
        return False
    # odd lot: if remaining after sell would be >0 and < min_shares, reject unless selling all
    remaining = qty_sellable - qty
    if 0 < remaining < min_shares:
        return False
    if qty < min_shares:
        # must sell entire sellable odd lot in one go
        return qty == qty_sellable
    if incr > 1 and qty % incr != 0 and qty != qty_sellable:
        return False
    return True


def etf_is_t0(etf_subtype: str | None, etf_rules: dict[str, Any]) -> bool:
    turnover = etf_rules.get("turnover") or {}
    key = (etf_subtype or "other").lower()
    rule = str(turnover.get(key, turnover.get("other", "T+1"))).upper()
    return rule == "T+0"


def quote_tradable(quote: dict[str, Any] | None) -> bool:
    if not quote:
        return False
    if quote.get("suspended") in (True, 1, "1", "true", "True"):
        return False
    close = quote.get("close")
    if close is None:
        return False
    try:
        c = float(close)
    except (TypeError, ValueError):
        return False
    return c == c  # not NaN
