# Market Data Pipeline

[![CI](../../actions/workflows/ci.yml/badge.svg)](../../actions/workflows/ci.yml)

A command-line pipeline that pulls daily stock and ETF prices from the Alpaca API, validates every row and stores it in PostgreSQL. It is built so that **rerunning it is safe**: no duplicate rows, and every run leaves a record.

**Python · PostgreSQL 18 · SQLAlchemy · Alembic · Docker Compose · Typer · pytest · ruff · GitHub Actions**

## How it works

```mermaid
flowchart LR
    A[Alpaca API] --> B[Fetch, all pages]
    B --> C[(raw_bars)]
    B --> D{Valid?}
    D -- yes --> E[(daily_bars)]
    D -- no --> F[(rejected_records)]
    B -. run totals .-> G[(pipeline_runs)]
```

A row is rejected if a price is zero or negative, volume is negative, or the high and low do not agree with the open and close.

## Quick start

You need Docker, [uv](https://docs.astral.sh/uv/) and a free Alpaca account (paper trading keys are enough).

```bash
cp .env.example .env          # fill in your values
docker compose up -d
uv sync
uv run alembic upgrade head
uv run python -m market_pipeline.cli run --symbols SPY,QQQ,TLT,GLD --start 2016-01-01 --end 2026-12-11
uv run python -m market_pipeline.cli symbols
```

## Commands

| Command | What it does |
|---|---|
| `run --symbols SPY,QQQ --start 2016-01-01` | Loads bars. Each symbol resumes from its latest stored day |
| `run ... --end 2026-12-11` | Stops at a chosen day (default: today) |
| `run ... --full` | Fetches the whole range again and updates changed rows |
| `status --limit 5` | Shows recent runs with row counts |
| `symbols` | Shows each symbol's first day, last day and bar count |

## Rerunning is safe

The same command (AAPL and MSFT, January 2024) run twice, on a database that already held part of the data:

| Run | Status | Fetched | Inserted | Updated | Rejected |
|---|---|---|---|---|---|
| First | success | 22 | 21 | 0 | 0 |
| Second | success | 2 | 0 | 0 | 0 |

The second run fetched only the latest stored day for each symbol and changed nothing.

## Data model

| Table | Holds | Key points |
|---|---|---|
| `daily_bars` | Clean prices | Primary key `(symbol, bar_date)`; records `feed`, `adjustment` and the run that wrote it |
| `raw_bars` | API rows as received | `JSONB` payload with retrieval time |
| `rejected_records` | Rows that failed validation | The row and the reason |
| `pipeline_runs` | One row per run | Status, timings, row counts and any error; UUIDv7 key |

## Design decisions

| Decision | Why |
|---|---|
| Upsert on `(symbol, bar_date)`, only when a value differs | Reruns change nothing, and revised prices update in place |
| Keep the raw API rows | Problems can be traced without calling the API again |
| Store rejected rows with a reason | Bad data is visible, and one bad row does not stop a load |
| Create the run record before fetching | A crash still leaves a trace |
| One transaction per symbol | A failure does not undo symbols already loaded |
| Re-fetch the latest stored day | A bar loaded during the trading day can be incomplete |
| `NUMERIC(18,4)` for prices | No floating-point rounding |

## Query the data

Daily returns for SPY:

```sql
SELECT bar_date, close,
       ROUND(close / LAG(close) OVER (ORDER BY bar_date) - 1, 5) AS daily_return
FROM daily_bars
WHERE symbol = 'SPY'
ORDER BY bar_date DESC
LIMIT 10;
```

## Tests

```bash
uv run ruff check .
uv run pytest
```

18 tests cover the API client, validation and loading, including reruns, changed prices, resuming and failed runs. The load tests need a separate database with `test` in its name, set as `TEST_DATABASE_URL`; without it they are skipped. CI runs on Postgres 18.

## Data notes

- Bars come from Alpaca's `sip` feed (all US exchanges). The free plan only serves it for data at least 15 minutes old, so use a past `--end` date.
- Prices are split and dividend adjusted (`adjustment=all`). Older history can change after a new dividend, so refresh with `--full`.

## Limitations

- Daily bars only.
- Runs are started manually.
- Incremental loading does not fill gaps before the latest stored day. Use `--full`.

## About

A learning project built with AI assistance, including much of the loading, CLI and test code.