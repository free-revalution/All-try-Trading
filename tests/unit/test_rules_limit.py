import math

from app.broker.models import Position
from app.broker.paper_broker import PaperBroker
from app.config import load_boards, load_etf_rules, load_fees
from app.strategy.base import OrderIntent


def _broker():
    return PaperBroker(
        1_000_000,
        fees_cfg=load_fees(),
        boards_cfg=load_boards(),
        etf_rules=load_etf_rules(),
        next_session_resolver=lambda d: "2024-01-03",
    )


def test_limit_up_buy_rejected():
    b = _broker()
    meta = {"SH600000": {"board": "main", "is_etf": False, "is_st": False}}
    q = {"SH600000": {"close": 11.0, "pre_close": 10.0}}  # +10% limit-up
    r = b.step("2024-01-02", [OrderIntent("SH600000", "buy", 100)], q, meta)
    assert any(x["reject_code"] == "LIMIT_UP" for x in r.rejects)


def test_suspended_rejected():
    b = _broker()
    meta = {"SH600000": {"board": "main", "is_etf": False}}
    q = {"SH600000": {"close": math.nan, "pre_close": 10.0}}
    r = b.step("2024-01-02", [OrderIntent("SH600000", "buy", 100)], q, meta)
    assert any(x["reject_code"] == "SUSPENDED_OR_NO_QUOTE" for x in r.rejects)


def test_no_short():
    b = _broker()
    meta = {"SH600000": {"board": "main", "is_etf": False}}
    q = {"SH600000": {"close": 10.0, "pre_close": 10.0}}
    r = b.step("2024-01-02", [OrderIntent("SH600000", "sell", 100)], q, meta)
    assert any(x["reject_code"] == "NO_SHORT" for x in r.rejects)


def test_init_cash_nav():
    b = _broker()
    assert b.nav({}) == b.init_cash
    assert b.cash_available == b.init_cash
    assert b.positions == {}
