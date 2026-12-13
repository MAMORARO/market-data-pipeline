from datetime import date, timezone
from typing import Optional

import typer
from sqlalchemy import func, select

from market_pipeline.database.connection import SessionLocal
from market_pipeline.database.models import DailyBar, PipelineRun
from market_pipeline.load import run_load

app = typer.Typer(help="Market data pipeline", no_args_is_help=True)


def _parse_date(value: str, name: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise typer.BadParameter(f"{name} must look like 2024-01-31") from None


@app.command()
def run(
    symbols: str = typer.Option(
        ..., "--symbols", "-s", help="Comma separated, e.g. AAPL,MSFT"
    ),
    start: str = typer.Option(..., "--start", help="First day, YYYY-MM-DD"),
    end: Optional[str] = typer.Option(
        None, "--end", help="Last day, YYYY-MM-DD (default: today)"
    ),
    full: bool = typer.Option(
        False, "--full", help="Ignore stored data and fetch the whole range"
    ),
) -> None:
    """Fetch, validate and load daily bars."""
    tickers = [s.strip().upper() for s in symbols.split(",") if s.strip()]
    if not tickers:
        raise typer.BadParameter("give at least one symbol")
    start_d = _parse_date(start, "start")
    end_d = _parse_date(end, "end") if end else date.today()
    if start_d > end_d:
        raise typer.BadParameter("start is after end")

    result = run_load(tickers, start_d, end_d, full=full)

    typer.echo(f"run      {result['run_id']}")
    typer.echo(f"status   {result['status']}")
    typer.echo(f"fetched  {result['fetched']}")
    typer.echo(f"inserted {result['inserted']}")
    typer.echo(f"updated  {result['updated']}")
    typer.echo(f"rejected {result['rejected']}")
    if result["error"]:
        typer.echo(f"error    {result['error']}")
    if result["status"] != "success":
        raise typer.Exit(code=1)


@app.command()
def status(limit: int = typer.Option(5, "--limit", "-n", min=1)) -> None:
    """Show the most recent pipeline runs."""
    with SessionLocal() as session:
        runs = session.scalars(
            select(PipelineRun).order_by(PipelineRun.started_at.desc()).limit(limit)
        ).all()
    if not runs:
        typer.echo("No runs yet.")
        return
    typer.echo(
        f"{'started (UTC)':<20} {'status':<8} {'fetched':>7} "
        f"{'inserted':>8} {'updated':>7} {'rejected':>8}"
    )
    for r in runs:
        when = r.started_at.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        typer.echo(
            f"{when:<20} {r.status:<8} {r.rows_fetched:>7} "
            f"{r.rows_inserted:>8} {r.rows_updated:>7} {r.rows_rejected:>8}"
        )


@app.command("symbols")
def list_symbols() -> None:
    """Show stored symbols with their first and last day."""
    with SessionLocal() as session:
        rows = session.execute(
            select(
                DailyBar.symbol,
                func.min(DailyBar.bar_date),
                func.max(DailyBar.bar_date),
                func.count(),
            )
            .group_by(DailyBar.symbol)
            .order_by(DailyBar.symbol)
        ).all()
    if not rows:
        typer.echo("No data stored yet.")
        return
    typer.echo(f"{'symbol':<8} {'first':<12} {'last':<12} {'bars':>6}")
    for symbol, first, last, count in rows:
        typer.echo(f"{symbol:<8} {first!s:<12} {last!s:<12} {count:>6}")


if __name__ == "__main__":
    app()
