from app.broker.models import Position
from app.broker.paper_broker import PaperBroker
from app.config import load_boards, load_etf_rules, load_fees
from app.strategy.base import OrderIntent


def _broker():
    sessions = {
        "2024-01-02": "2024-01-03",
        "2024-01-03": "2024-01-04",
    }

    def nxt(d):
        return sessions.get(str(d)[:10])

    return PaperBroker(
        1_000_000,
        fees_cfg=load_fees(),
        boards_cfg=load_boards(),
        etf_rules=load_etf_rules(),
        next_session_resolver=nxt,
    )


META = {
    "SH600000": {"board": "main", "is_etf": False, "is_st": False},
    "SZ000001": {"board": "main", "is_etf": False, "is_st": False},
}


def test_t1_cannot_sell_same_day():
    b = _broker()
    q = {"SH600000": {"close": 10.0, "pre_close": 10.0}}
    r1 = b.step("2024-01-02", [OrderIntent("SH600000", "buy", 100)], q, META)
    assert len(r1.fills) == 1
    r2 = b.step("2024-01-02", [OrderIntent("SH600000", "sell", 100)], q, META)
    assert any(x["reject_code"] == "INSUFFICIENT_SELLABLE" for x in r2.rejects)
    r3 = b.step("2024-01-03", [OrderIntent("SH600000", "sell", 100)], q, META)
    assert len(r3.fills) == 1


def test_sell_cash_reusable_same_day():
    b = _broker()
    b.positions["SH600000"] = Position("SH600000", qty_total=100, qty_sellable=100, avg_cost=10.0)
    # small buffer covers fee drag so sell proceeds can fund the same-day buy
    b.cash_available = 20.0
    quotes = {
        "SH600000": {"close": 10.0, "pre_close": 10.0},
        "SZ000001": {"close": 10.0, "pre_close": 10.0},
    }
    r = b.step(
        "2024-01-02",
        [
            OrderIntent("SH600000", "sell", 100),
            OrderIntent("SZ000001", "buy", 100),
        ],
        quotes,
        META,
    )
    assert len(r.fills) == 2
    assert {f.instrument for f in r.fills} == {"SH600000", "SZ000001"}
