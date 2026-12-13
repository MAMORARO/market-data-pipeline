import os

import pytest
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

load_dotenv()
TEST_URL = os.getenv("TEST_DATABASE_URL")


@pytest.fixture(scope="session")
def engine():
    if not TEST_URL:
        pytest.skip("TEST_DATABASE_URL is not set")
    eng = create_engine(TEST_URL)
    # Safety: these tests wipe tables, so never point them at the real database.
    if "test" not in (eng.url.database or ""):
        pytest.exit("TEST_DATABASE_URL must name a database containing 'test'")

    from market_pipeline.database import models  # noqa: F401
    from market_pipeline.database.base import Base

    Base.metadata.drop_all(eng)
    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture
def db(engine, monkeypatch):
    with engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE raw_bars, rejected_records, daily_bars, pipeline_runs "
                "RESTART IDENTITY CASCADE"
            )
        )
    from market_pipeline import load

    monkeypatch.setattr(
        load, "SessionLocal", sessionmaker(bind=engine, autoflush=False)
    )
    return engine
