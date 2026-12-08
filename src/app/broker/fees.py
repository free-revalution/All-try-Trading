"""Fee calculator — configurable from fees.yaml (reviewed 2026-12-07)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal


@dataclass(frozen=True)
class FeeBreakdown:
    commission: float
    stamp_duty: float
    transfer_fee: float
    other_fee: float = 0.0

    @property
    def total(self) -> float:
        return self.commission + self.stamp_duty + self.transfer_fee + self.other_fee


def _schedule(fees_cfg: dict[str, Any], is_etf: bool) -> dict[str, float]:
    key = "etf" if is_etf else "stock"
    block = fees_cfg.get(key) or fees_cfg.get("stock") or {}
    return {
        "commission_rate": float(block.get("commission_rate", 0.0)),
        "commission_min": float(block.get("commission_min", 0.0)),
        "stamp_duty_rate": float(block.get("stamp_duty_rate", 0.0)),
        "transfer_fee_rate": float(block.get("transfer_fee_rate", 0.0)),
    }


def calc_fees(
    *,
    side: Literal["buy", "sell"],
    turnover: float,
    is_etf: bool,
    fees_cfg: dict[str, Any],
) -> FeeBreakdown:
    """Single-fill fee formula from the project spec.

    commission = max(turnover * rate, min) if min > 0 else turnover * rate
    stamp = turnover * stamp_duty_rate if sell and rate > 0 else 0
    transfer = turnover * transfer_fee_rate
    """
    if turnover < 0:
        raise ValueError("turnover must be >= 0")
    sch = _schedule(fees_cfg, is_etf)
    raw = turnover * sch["commission_rate"]
    min_c = sch["commission_min"]
    commission = max(raw, min_c) if min_c > 0 else raw
    stamp = 0.0
    if side == "sell" and sch["stamp_duty_rate"] > 0:
        stamp = turnover * sch["stamp_duty_rate"]
    transfer = turnover * sch["transfer_fee_rate"]
    return FeeBreakdown(commission=commission, stamp_duty=stamp, transfer_fee=transfer)
