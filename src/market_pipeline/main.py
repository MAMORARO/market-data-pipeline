from sqlalchemy import text

from market_pipeline.database.connection import engine


def main():
    with engine.connect() as connection:
        result = connection.execute(text("SELECT version()"))
        print(result.scalar())


if __name__ == "__main__":
    main()