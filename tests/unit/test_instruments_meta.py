from app.meta.instruments import build_instruments_frame, infer_board


def test_infer_boards():
    assert infer_board("SH600000") == "main"
    assert infer_board("SZ300750") == "chinext"
    assert infer_board("SH688981") == "star"
    assert infer_board("SH510300") == "etf"


def test_build_frame_columns():
    df = build_instruments_frame(["SH600000", "SH510300"])
    assert list(df.columns)[0] == "instrument"
    assert bool(df.loc[df.instrument == "SH510300", "is_etf"].iloc[0]) is True
