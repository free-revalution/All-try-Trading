"""Strategy base types (OrderIntent shared with PaperBroker in Phase 2)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal

import pandas as pd


@dataclass(frozen=True)
class OrderIntent:
    instrument: str
    side: Literal["buy", "sell"]
    quantity: int
    order_type: Literal["market_close"] = "market_close"
    reason: str = ""


class Strategy(ABC):
    @abstractmethod
    def generate(self, pred: pd.DataFrame, positions: dict, cash: float) -> list[OrderIntent]:
        ...
