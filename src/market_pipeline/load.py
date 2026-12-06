from datetime import date, datetime, timezone

from sqlalchemy import func, literal_column, or_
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
COMPARE = ("open", "high", "low", "close", "volume", "adjustment", "feed")


def _upsert(session, rows: list[dict]) -> tuple[int, int]:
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
            where=or_(
                *[getattr(DailyBar, c).is_distinct_from(getattr(ex, c)) for c in COMPARE]
            ),
        ).returning(literal_column("(xmax = 0)").label("inserted"))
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
    feed: str = "iex",
) -> dict:
    with SessionLocal() as session:
        run = PipelineRun(status="running")
        session.add(run)
        session.flush()
        run_id = run.id
        session.commit()

        fetched = inserted = updated = rejected_count = 0
        try:
            for symbol in symbols:
                raw = fetch_bars(symbol, start, end, adjustment=adjustment, feed=feed)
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
                session.commit()

            status, error = "success", None
        except Exception as exc:
            session.rollback()
            status, error = "failed", str(exc)[:2000]

        run = session.get(PipelineRun, run_id)
        run.status = status
        run.finished_at = datetime.now(timezone.utc)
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
