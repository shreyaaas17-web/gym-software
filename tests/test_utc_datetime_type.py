import unittest
from datetime import datetime, timedelta, timezone

from sqlalchemy import Column, Integer, MetaData, Table, create_engine

from app.models.types import TIMESTAMP


class UTCDateTimeTests(unittest.TestCase):
    def test_sqlite_round_trip_returns_aware_utc_for_aware_and_naive_inputs(self):
        engine = create_engine("sqlite://")
        metadata = MetaData()
        events = Table(
            "events",
            metadata,
            Column("id", Integer, primary_key=True),
            Column("occurred_at", TIMESTAMP, nullable=False),
        )
        metadata.create_all(engine)

        aware_input = datetime(
            2025,
            1,
            2,
            3,
            4,
            tzinfo=timezone(timedelta(hours=5, minutes=30)),
        )
        naive_input = datetime(2025, 1, 2, 3, 4)
        with engine.begin() as connection:
            connection.execute(
                events.insert(),
                [
                    {"occurred_at": aware_input},
                    {"occurred_at": naive_input},
                ],
            )
            result = connection.execute(
                events.select().order_by(events.c.id)
            ).mappings().all()
        values = [row["occurred_at"] for row in result]

        self.assertEqual(values[0], aware_input.astimezone(timezone.utc))
        self.assertEqual(values[1], naive_input.replace(tzinfo=timezone.utc))
        self.assertTrue(all(value.utcoffset() == timedelta(0) for value in values))
        engine.dispose()


if __name__ == "__main__":
    unittest.main()
