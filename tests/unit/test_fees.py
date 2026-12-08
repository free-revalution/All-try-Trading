from app.broker.fees import calc_fees
from app.config import load_fees


def test_stamp_duty_stock_sell_only():
    fees = load_fees()
    buy = calc_fees(side="buy", turnover=100_000, is_etf=False, fees_cfg=fees)
    sell = calc_fees(side="sell", turnover=100_000, is_etf=False, fees_cfg=fees)
    assert buy.stamp_duty == 0.0
    assert sell.stamp_duty == 100_000 * fees["stock"]["stamp_duty_rate"]


def test_etf_no_stamp():
    fees = load_fees()
    sell = calc_fees(side="sell", turnover=100_000, is_etf=True, fees_cfg=fees)
    assert sell.stamp_duty == 0.0


def test_min_commission():
    fees = load_fees()
    # tiny turnover → commission floors at commission_min
    tiny = calc_fees(side="buy", turnover=100.0, is_etf=False, fees_cfg=fees)
    assert tiny.commission == fees["stock"]["commission_min"]
