"""Verify that a background worker can reach its configured database."""
from sqlalchemy import text

from app.core.database import engine


def main() -> None:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))


if __name__ == "__main__":
    main()
