"""Rule-level A-share / ETF paper broker (Phase 2).

Order of step() (must match the project spec):
1. Unlock prior T+1 buys into qty_sellable
2. Sort intents: sells first, then buys
3. Per intent: quote/meta checks → limit → lot → cash/sellable → fill
4. Mark-to-market nav; persist fills / rejects / snapshot
"""

from __future__ import annotations

from copy import deepcopy
from datetime import date, datetime, timezone
from typing import Any

from app.broker.fees import calc_fees
from app.broker.models import Fill, Position, StepResult
from app.broker.rules import (
    etf_is_t0,
    is_limit_down,
    is_limit_up,
    limit_pct_for,
    lot_ok,
    quote_tradable,
)
from app.broker.store import LedgerStore
from app.strategy.base import OrderIntent


def _as_date_str(d: date | datetime | str) -> str:
    if isinstance(d, datetime):
        return d.date().isoformat()
    if isinstance(d, date):
        return d.isoformat()
    return str(d)[:10]


class PaperBroker:
    def __init__(
        self,
        init_cash: float,
        *,
        account_id: str = "default",
        fees_cfg: dict[str, Any] | None = None,
        boards_cfg: dict[str, Any] | None = None,
        etf_rules: dict[str, Any] | None = None,
        store: LedgerStore | None = None,
        deal_price: str = "close",
        allow_short: bool = False,
        next_session_resolver=None,
    ) -> None:
        if init_cash <= 0:
            raise ValueError("init_cash must be > 0")
        self.init_cash = float(init_cash)
        self.account_id = account_id
        self.cash_available = float(init_cash)
        self.positions: dict[str, Position] = {}
        # in-memory pending unlock: unlock_date -> {instrument: qty}
        self._pending: dict[str, dict[str, int]] = {}
        self.fees_cfg = fees_cfg or {}
        self.boards_cfg = boards_cfg or {}
        self.etf_rules = etf_rules or {}
        self.store = store
        self.deal_price = deal_price
        self.allow_short = allow_short
        self._next_session = next_session_resolver or (lambda d: None)
        self._eps = float((self.boards_cfg or {}).get("eps", 1e-6))
        self._enabled_boards = set((self.boards_cfg or {}).get("v1_enabled_boards") or ["main", "chinext", "etf"])
        if self.store:
            self.store.ensure_account(
                self.account_id, self.init_cash, datetime.now(timezone.utc).isoformat()
            )

    def nav(self, quotes: dict[str, dict[str, Any]] | None = None) -> float:
        total = self.cash_available
        quotes = quotes or {}
        for inst, pos in self.positions.items():
            if pos.qty_total <= 0:
                continue
            px = None
            q = quotes.get(inst) or {}
            if q.get(self.deal_price) is not None:
                try:
                    px = float(q[self.deal_price])
                except (TypeError, ValueError):
                    px = None
            if px is None or px != px:
                px = pos.avg_cost
            total += pos.qty_total * px
        return total

    def _meta(self, instruments_meta: dict[str, dict[str, Any]], instrument: str) -> dict[str, Any]:
        return instruments_meta.get(instrument) or instruments_meta.get(instrument.upper()) or {}

    def _unlock(self, trade_date: str) -> None:
        pending_map = self._pending.pop(trade_date, {})
        if self.store:
            for inst, qty in self.store.pop_pending_unlock(self.account_id, trade_date):
                pending_map[inst] = pending_map.get(inst, 0) + qty
        for inst, qty in pending_map.items():
            pos = self.positions.get(inst)
            if not pos:
                continue
            pos.qty_sellable = min(pos.qty_total, pos.qty_sellable + qty)

    def _schedule_unlock(self, trade_date: str, instrument: str, qty: int) -> None:
        nxt = self._next_session(trade_date)
        if nxt is None:
            # unit tests can pass explicit unlock via next_session_resolver
            # if missing, unlock never happens until caller provides resolver
            unlock = f"{trade_date}__NEXT"
        else:
            unlock = _as_date_str(nxt)
        bucket = self._pending.setdefault(unlock, {})
        bucket[instrument] = bucket.get(instrument, 0) + qty
        if self.store:
            self.store.add_pending_unlock(self.account_id, unlock, instrument, qty)

    def _reject(
        self,
        result: StepResult,
        intent: OrderIntent,
        trade_date: str,
        code: str,
        reason: str,
    ) -> None:
        result.rejects.append(
            {
                "instrument": intent.instrument,
                "side": intent.side,
                "qty": intent.quantity,
                "reject_code": code,
                "reason": reason,
            }
        )
        if self.store:
            self.store.insert_order(
                trade_date=trade_date,
                instrument=intent.instrument,
                side=intent.side,
                qty=intent.quantity,
                status="rejected",
                reject_code=code,
                reason=reason,
            )

    def step(
        self,
        trade_date: date | datetime | str,
        intents: list[OrderIntent],
        quotes: dict[str, dict[str, Any]],
        instruments_meta: dict[str, dict[str, Any]],
    ) -> StepResult:
        td = _as_date_str(trade_date)
        self._unlock(td)

        ordered = sorted(intents, key=lambda x: 0 if x.side == "sell" else 1)
        result = StepResult()

        for intent in ordered:
            inst = intent.instrument
            meta = self._meta(instruments_meta, inst)
            quote = quotes.get(inst) or quotes.get(inst.upper())
            board = str(meta.get("board") or "main")
            is_etf = bool(meta.get("is_etf") or board == "etf")
            is_st = bool(meta.get("is_st", False))
            etf_subtype = meta.get("etf_subtype")

            if board not in self._enabled_boards and not is_etf:
                self._reject(result, intent, td, "BOARD_DISABLED", f"board {board} not in v1_enabled_boards")
                continue

            if not quote_tradable(quote):
                self._reject(result, intent, td, "SUSPENDED_OR_NO_QUOTE", "missing/NaN close or suspended")
                continue

            close = float(quote["close"])
            pre_close = float(quote.get("pre_close") or quote.get("preclose") or close)
            # optional explicit limit prices win if present
            limit_up_px = quote.get("limit_up")
            limit_down_px = quote.get("limit_down")
            lp = limit_pct_for(self.boards_cfg, board if not is_etf else "etf", is_st)

            if intent.side == "buy":
                hit_up = False
                if limit_up_px is not None:
                    hit_up = close >= float(limit_up_px) - self._eps
                else:
                    hit_up = is_limit_up(close, pre_close, lp, self._eps)
                if hit_up:
                    self._reject(result, intent, td, "LIMIT_UP", "close at limit-up; buy rejected")
                    continue
            else:
                hit_dn = False
                if limit_down_px is not None:
                    hit_dn = close <= float(limit_down_px) + self._eps
                else:
                    hit_dn = is_limit_down(close, pre_close, lp, self._eps)
                if hit_dn:
                    self._reject(result, intent, td, "LIMIT_DOWN", "close at limit-down; sell rejected")
                    continue

            pos = self.positions.get(inst) or Position(instrument=inst)

            if intent.side == "sell":
                if pos.qty_sellable <= 0 or intent.quantity > pos.qty_sellable:
                    code = "NO_SHORT" if pos.qty_total <= 0 else "INSUFFICIENT_SELLABLE"
                    self._reject(result, intent, td, code, "sell quantity exceeds sellable / no position")
                    continue
                if not lot_ok(
                    side="sell",
                    qty=intent.quantity,
                    board="etf" if is_etf else board,
                    boards=self.boards_cfg,
                    qty_sellable=pos.qty_sellable,
                ):
                    self._reject(result, intent, td, "LOT_SIZE", "sell lot / odd-lot rule failed")
                    continue
            else:
                if not lot_ok(
                    side="buy",
                    qty=intent.quantity,
                    board="etf" if is_etf else board,
                    boards=self.boards_cfg,
                ):
                    self._reject(result, intent, td, "LOT_SIZE", "buy lot / min shares failed")
                    continue

            price = float(quote.get(self.deal_price, close))
            turnover = price * intent.quantity
            fees = calc_fees(side=intent.side, turnover=turnover, is_etf=is_etf, fees_cfg=self.fees_cfg)

            if intent.side == "buy":
                need = turnover + fees.total
                if need > self.cash_available + 1e-9:
                    self._reject(result, intent, td, "INSUFFICIENT_CASH", f"need {need:.2f} have {self.cash_available:.2f}")
                    continue
                # apply buy
                new_qty = pos.qty_total + intent.quantity
                pos.avg_cost = (
                    (pos.avg_cost * pos.qty_total + turnover) / new_qty if new_qty else 0.0
                )
                pos.qty_total = new_qty
                # T+0 ETF: immediately sellable; else schedule unlock
                if is_etf and etf_is_t0(etf_subtype, self.etf_rules):
                    pos.qty_sellable += intent.quantity
                else:
                    self._schedule_unlock(td, inst, intent.quantity)
                self.cash_available -= need
                self.positions[inst] = pos
            else:
                # sell
                proceeds = turnover - fees.total
                pos.qty_total -= intent.quantity
                pos.qty_sellable -= intent.quantity
                if pos.qty_total <= 0:
                    pos.qty_total = 0
                    pos.qty_sellable = 0
                    pos.avg_cost = 0.0
                    self.positions.pop(inst, None)
                else:
                    self.positions[inst] = pos
                self.cash_available += proceeds

            fill = Fill(
                instrument=inst,
                side=intent.side,
                price=price,
                qty=intent.quantity,
                commission=fees.commission,
                stamp_duty=fees.stamp_duty,
                transfer_fee=fees.transfer_fee,
            )
            result.fills.append(fill)
            if self.store:
                oid = self.store.insert_order(
                    trade_date=td,
                    instrument=inst,
                    side=intent.side,
                    qty=intent.quantity,
                    status="filled",
                    reason=intent.reason,
                )
                self.store.insert_fill(oid, fill)

        mtm = {}
        for inst, pos in self.positions.items():
            q = quotes.get(inst) or {}
            try:
                mtm[inst] = float(q.get(self.deal_price, pos.avg_cost))
            except (TypeError, ValueError):
                mtm[inst] = pos.avg_cost

        result.cash = self.cash_available
        result.nav = self.nav(quotes)
        result.positions = deepcopy(self.positions)

        if self.store:
            self.store.save_cash(self.account_id, td, result.cash, result.nav)
            self.store.save_positions(self.account_id, td, self.positions, mtm)

        return result
