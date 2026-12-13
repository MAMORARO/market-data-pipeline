from datetime import UTC, date, datetime

from sqlalchemy import func, literal_column, or_, select
from sqlalchemy.dialects.postgresql import insert

from market_pipeline.clients.alpaca import fetch_bars
from market_pipeline.database.connection import SessionLocal
from market_pipeline.database.models import (
    DailyBar,
    PipelineRun,
    RawBar,
    RejectedRecord,
)
from market_pipeline.validation import validate_bars

CHUNK = 1000
# Columns compared and updated when a bar already exists.
COMPARE = ("open", "high", "low", "close", "volume", "adjustment", "feed")


def _start_for(session, symbol: str, requested_start: date, full: bool) -> date:
    """Incremental loading: resume from the latest stored day.

    The latest day is fetched again on purpose, because a bar loaded during
    the trading day can be incomplete. The upsert makes the overlap harmless.
    """
    if full:
        return requested_start
    latest = session.scalar(
        select(func.max(DailyBar.bar_date)).where(DailyBar.symbol == symbol)
    )
    if latest is None:
        return requested_start
    return max(requested_start, latest)


def _upsert(session, rows: list[dict]) -> tuple[int, int]:
    """Insert new bars, update changed ones, skip identical ones."""
    inserted = updated = 0
    for i in range(0, len(rows), CHUNK):
        stmt = insert(DailyBar).values(rows[i : i + CHUNK])
        ex = stmt.excluded
        stmt = stmt.on_conflict_do_update(
            index_elements=["symbol", "bar_date"],
            set_={
                **{c: getattr(ex, c) for c in COMPARE},
                "run_id": ex.run_id,
                "loaded_at": func.now(),
            },
            # Only touch the row when something really changed.
            where=or_(
                *[getattr(DailyBar, c).is_distinct_from(getattr(ex, c)) for c in COMPARE]
            ),
        ).returning(literal_column("(xmax = 0)").label("inserted"))
        # xmax = 0 is true for a freshly inserted row and false for an updated one.
        for row in session.execute(stmt):
            if row.inserted:
                inserted += 1
            else:
                updated += 1
    return inserted, updated


def run_load(
    symbols: list[str],
    start: date,
    end: date,
    adjustment: str = "all",
    feed: str = "sip",
    full: bool = False,
) -> dict:
    with SessionLocal() as session:
        # Commit the run first, so a crash still leaves a record.
        run = PipelineRun(status="running")
        session.add(run)
        session.flush()
        run_id = run.id
        session.commit()

        fetched = inserted = updated = rejected_count = 0
        try:
            for symbol in symbols:
                symbol_start = _start_for(session, symbol, start, full)
                if symbol_start > end:
                    continue

                raw = fetch_bars(
                    symbol, symbol_start, end, adjustment=adjustment, feed=feed
                )
                valid, rejected = validate_bars(symbol, raw)

                session.add_all(
                    RawBar(run_id=run_id, symbol=symbol, payload=r) for r in raw
                )
                session.add_all(
                    RejectedRecord(
                        run_id=run_id,
                        symbol=symbol,
                        record=r["record"],
                        reason=r["reason"],
                    )
                    for r in rejected
                )
                if valid:
                    rows = [
                        {
                            **bar.model_dump(),
                            "adjustment": adjustment,
                            "feed": feed,
                            "run_id": run_id,
                        }
                        for bar in valid
                    ]
                    ins, upd = _upsert(session, rows)
                    inserted += ins
                    updated += upd

                fetched += len(raw)
                rejected_count += len(rejected)
                session.commit()  # one symbol is one unit of work

            status, error = "success", None
        except Exception as exc: # noqa: BLE001 - any failure must be recorded on the run
            session.rollback()  # discards only the symbol that failed
            status, error = "failed", str(exc)[:2000]

        run = session.get(PipelineRun, run_id)
        run.status = status
        run.finished_at = datetime.now(UTC)
        run.rows_fetched = fetched
        run.rows_inserted = inserted
        run.rows_updated = updated
        run.rows_rejected = rejected_count
        run.error = error
        session.commit()

        return {
            "run_id": str(run_id),
            "status": status,
            "fetched": fetched,
            "inserted": inserted,
            "updated": updated,
            "rejected": rejected_count,
            "error": error,
        }
