from app.broker.paper_broker import PaperBroker
from app.config import load_boards, load_etf_rules, load_fees
from app.strategy.base import OrderIntent


def test_lot_size_main():
    b = PaperBroker(
        1_000_000,
        fees_cfg=load_fees(),
        boards_cfg=load_boards(),
        etf_rules=load_etf_rules(),
        next_session_resolver=lambda d: "2024-01-03",
    )
    meta = {"SH600000": {"board": "main", "is_etf": False}}
    q = {"SH600000": {"close": 10.0, "pre_close": 10.0}}
    bad = b.step("2024-01-02", [OrderIntent("SH600000", "buy", 150)], q, meta)
    assert any(x["reject_code"] == "LOT_SIZE" for x in bad.rejects)
    ok = b.step("2024-01-02", [OrderIntent("SH600000", "buy", 100)], q, meta)
    assert len(ok.fills) == 1
