from app.broker.models import Position
from app.broker.paper_broker import PaperBroker
from app.config import load_boards, load_etf_rules, load_fees
from app.strategy.base import OrderIntent


def _broker():
    sessions = {"2024-01-02": "2024-01-03"}
    return PaperBroker(
        1_000_000,
        fees_cfg=load_fees(),
        boards_cfg=load_boards(),
        etf_rules=load_etf_rules(),
        next_session_resolver=lambda d: sessions.get(str(d)[:10]),
    )


def test_etf_no_stamp_on_fill():
    b = _broker()
    meta = {"SH510300": {"board": "etf", "is_etf": True, "etf_subtype": "equity"}}
    q = {"SH510300": {"close": 3.5, "pre_close": 3.5}}
    # seed sellable
    b.positions["SH510300"] = Position("SH510300", 1000, 1000, 3.5)
    r = b.step("2024-01-02", [OrderIntent("SH510300", "sell", 100)], q, meta)
    assert len(r.fills) == 1
    assert r.fills[0].stamp_duty == 0.0


def test_etf_t0_subtype():
    b = _broker()
    bond_meta = {"SH511010": {"board": "etf", "is_etf": True, "etf_subtype": "bond"}}
    equity_meta = {"SH510300": {"board": "etf", "is_etf": True, "etf_subtype": "equity"}}
    q_bond = {"SH511010": {"close": 100.0, "pre_close": 100.0}}
    q_eq = {"SH510300": {"close": 3.5, "pre_close": 3.5}}

    r_buy = b.step("2024-01-02", [OrderIntent("SH511010", "buy", 100)], q_bond, bond_meta)
    assert len(r_buy.fills) == 1
    r_sell = b.step("2024-01-02", [OrderIntent("SH511010", "sell", 100)], q_bond, bond_meta)
    assert len(r_sell.fills) == 1  # T+0 bond ETF

    b2 = _broker()
    r_buy2 = b2.step("2024-01-02", [OrderIntent("SH510300", "buy", 100)], q_eq, equity_meta)
    assert len(r_buy2.fills) == 1
    r_sell2 = b2.step("2024-01-02", [OrderIntent("SH510300", "sell", 100)], q_eq, equity_meta)
    assert any(x["reject_code"] == "INSUFFICIENT_SELLABLE" for x in r_sell2.rejects)
