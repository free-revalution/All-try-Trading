"""PaperBroker domain models."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Position:
    instrument: str
    qty_total: int = 0
    qty_sellable: int = 0
    avg_cost: float = 0.0


@dataclass
class CashLedger:
    cash_available: float
    nav: float


@dataclass
class Fill:
    instrument: str
    side: str
    price: float
    qty: int
    commission: float = 0.0
    stamp_duty: float = 0.0
    transfer_fee: float = 0.0
    other_fee: float = 0.0

    @property
    def fee_total(self) -> float:
        return self.commission + self.stamp_duty + self.transfer_fee + self.other_fee


@dataclass
class StepResult:
    fills: list[Fill] = field(default_factory=list)
    rejects: list[dict[str, Any]] = field(default_factory=list)
    cash: float = 0.0
    nav: float = 0.0
    positions: dict[str, Position] = field(default_factory=dict)
