from datetime import date

from sqlalchemy import text

from market_pipeline import load
from market_pipeline.load import run_load

GOOD_1 = {"o": 10, "h": 12, "l": 9, "c": 11, "v": 100, "t": "2024-01-02T05:00:00Z"}
GOOD_2 = {"o": 11, "h": 13, "l": 10, "c": 12, "v": 200, "t": "2024-01-03T05:00:00Z"}
BAD = {"o": 10, "h": 8, "l": 9, "c": 11, "v": 5, "t": "2024-01-04T05:00:00Z"}
ARGS = (["AAPL"], date(2024, 1, 1), date(2024, 1, 31))


def count(engine, table):
    with engine.connect() as conn:
        return conn.execute(text(f"select count(*) from {table}")).scalar()


def fake_fetch(rows):
    def _fetch(symbol, start, end, adjustment="all", feed="iex"):
        return list(rows)

    return _fetch


def test_running_twice_creates_no_duplicates(db, monkeypatch):
    monkeypatch.setattr(load, "fetch_bars", fake_fetch([GOOD_1, GOOD_2, BAD]))

    first = run_load(*ARGS, full=True)
    assert first["status"] == "success"
    assert (first["fetched"], first["inserted"], first["updated"], first["rejected"]) == (3, 2, 0, 1)

    second = run_load(*ARGS, full=True)
    assert (second["inserted"], second["updated"]) == (0, 0)

    assert count(db, "daily_bars") == 2
    assert count(db, "pipeline_runs") == 2
    assert count(db, "raw_bars") == 6
    assert count(db, "rejected_records") == 2


def test_changed_values_are_updated_not_duplicated(db, monkeypatch):
    monkeypatch.setattr(load, "fetch_bars", fake_fetch([GOOD_1]))
    run_load(*ARGS, full=True)

    revised = {**GOOD_1, "c": 11.5}
    monkeypatch.setattr(load, "fetch_bars", fake_fetch([revised]))
    result = run_load(*ARGS, full=True)

    assert (result["inserted"], result["updated"]) == (0, 1)
    assert count(db, "daily_bars") == 1


def test_incremental_run_resumes_from_latest_stored_day(db, monkeypatch):
    starts = []

    def recording_fetch(symbol, start, end, adjustment="all", feed="iex"):
        starts.append(start)
        return [GOOD_1, GOOD_2]

    monkeypatch.setattr(load, "fetch_bars", recording_fetch)
    run_load(*ARGS)
    run_load(*ARGS)
    assert starts == [date(2024, 1, 1), date(2024, 1, 3)]


def test_failure_is_recorded_on_the_run(db, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("api down")

    monkeypatch.setattr(load, "fetch_bars", boom)
    result = run_load(*ARGS, full=True)

    assert result["status"] == "failed"
    assert "api down" in result["error"]
    with db.connect() as conn:
        row = conn.execute(text("select status, finished_at from pipeline_runs")).one()
    assert row.status == "failed" and row.finished_at is not None
