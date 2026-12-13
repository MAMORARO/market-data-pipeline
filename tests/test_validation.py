from datetime import date
from decimal import Decimal

from market_pipeline.validation import validate_bars


def raw(o=10, h=12, l=9, c=11, v=5, t="2024-01-02T05:00:00Z"):
    return {"o": o, "h": h, "l": l, "c": c, "v": v, "t": t}


def test_good_bar_is_valid():
    ok, bad = validate_bars("AAPL", [raw()])
    assert len(ok) == 1 and not bad
    assert ok[0].close == Decimal("11")


def test_timestamp_becomes_the_same_calendar_day():
    ok, _ = validate_bars("AAPL", [raw(t="2024-01-02T05:00:00Z")])
    assert ok[0].bar_date == date(2024, 1, 2)


def test_high_below_low_is_rejected():
    ok, bad = validate_bars("AAPL", [raw(h=8, l=9)])
    assert not ok and len(bad) == 1
    assert "high" in bad[0]["reason"]


def test_high_below_open_or_close_is_rejected():
    ok, bad = validate_bars("AAPL", [raw(o=10, h=10.5, l=9, c=11)])
    assert not ok and len(bad) == 1


def test_negative_price_is_rejected():
    ok, bad = validate_bars("AAPL", [raw(o=-5)])
    assert not ok and len(bad) == 1


def test_negative_volume_is_rejected():
    ok, bad = validate_bars("AAPL", [raw(v=-1)])
    assert not ok and len(bad) == 1


def test_missing_field_is_rejected_without_crashing():
    row = raw()
    del row["c"]
    ok, bad = validate_bars("AAPL", [row])
    assert not ok and len(bad) == 1


def test_text_price_is_rejected():
    ok, bad = validate_bars("AAPL", [raw(o="abc")])
    assert not ok and len(bad) == 1


def test_duplicate_date_in_a_batch_is_rejected():
    ok, bad = validate_bars("AAPL", [raw(), raw()])
    assert len(ok) == 1 and len(bad) == 1
    assert "duplicate" in bad[0]["reason"]


def test_one_bad_row_does_not_stop_the_good_ones():
    rows = [raw(t="2024-01-02T05:00:00Z"), raw(v=-1, t="2024-01-03T05:00:00Z")]
    ok, bad = validate_bars("AAPL", rows)
    assert len(ok) == 1 and len(bad) == 1
