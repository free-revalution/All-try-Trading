"""Top-K dropout strategy — score-tail drop (seeded if random mode)."""

from __future__ import annotations

from app.strategy.base import OrderIntent, Strategy
import pandas as pd


class TopkDropout(Strategy):
    def __init__(
        self,
        topk: int = 50,
        n_drop: int = 5,
        seed: int = 42,
        lot_size: int = 100,
        max_names: int | None = None,
    ) -> None:
        self.topk = topk
        self.n_drop = n_drop
        self.seed = seed
        self.lot_size = lot_size
        self.max_names = max_names or topk

    def generate(
        self,
        pred: pd.DataFrame,
        positions: dict,
        cash: float,
        *,
        prices: dict[str, float] | None = None,
    ) -> list[OrderIntent]:
        """Convert cross-section scores into OrderIntents (share quantities).

        - Hold top_k by score.
        - Sell names held but outside keep set (score-tail / dropout).
        - Buy new names entering keep set, equal-weight with available cash.
        """
        if pred is None or pred.empty:
            return []
        df = pred.copy()
        if "score" not in df.columns or "instrument" not in df.columns:
            raise ValueError("pred must have instrument, score columns")
        df["instrument"] = df["instrument"].astype(str)
        ranked = df.sort_values("score", ascending=False)
        keep = list(ranked.head(self.topk)["instrument"])
        keep_set = set(keep)

        held = {str(k): v for k, v in positions.items()}
        intents: list[OrderIntent] = []

        def _sellable(pos) -> int:
            if isinstance(pos, dict):
                return int(pos.get("qty_sellable", 0) or 0)
            return int(getattr(pos, "qty_sellable", 0) or 0)

        # sells first logically (broker also reorders)
        for inst, pos in held.items():
            qty_sellable = _sellable(pos)
            if inst not in keep_set and qty_sellable > 0:
                intents.append(
                    OrderIntent(instrument=inst, side="sell", quantity=qty_sellable, reason="dropout")
                )

        # approximate cash after sells for buys
        prices = prices or {}
        est_cash = float(cash)
        for it in intents:
            px = float(prices.get(it.instrument, 0) or 0)
            if px > 0:
                est_cash += px * it.quantity

        buy_candidates = [i for i in keep if i not in held][: self.max_names]
        if not buy_candidates or est_cash <= 0:
            return intents

        per = est_cash / max(len(buy_candidates), 1)
        for inst in buy_candidates:
            px = float(prices.get(inst, 0) or 0)
            if px <= 0:
                continue
            raw = int(per / px)
            qty = (raw // self.lot_size) * self.lot_size
            if qty < self.lot_size:
                continue
            intents.append(OrderIntent(instrument=inst, side="buy", quantity=qty, reason="topk_enter"))
        return intents
