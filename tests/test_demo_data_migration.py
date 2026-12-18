import importlib.util
import unittest
from pathlib import Path

import sqlalchemy as sa
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext


MIGRATION_FILE = (
    Path(__file__).resolve().parents[1]
    / "alembic"
    / "versions"
    / "a6b27f4c9d10_gym_memberships_and_utc_timestamps.py"
)


def load_migration():
    spec = importlib.util.spec_from_file_location("gymflow_migration", MIGRATION_FILE)
    if spec is None or spec.loader is None:
        raise RuntimeError("Unable to load gym-flow migration module.")
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    return migration


class DemoDataMigrationTests(unittest.TestCase):
    def test_demo_flags_are_added_backfilled_and_idempotent(self):
        migration = load_migration()
        engine = sa.create_engine("sqlite://")
        metadata = sa.MetaData()
        users = sa.Table(
            "users",
            metadata,
            sa.Column("user_id", sa.String, primary_key=True),
            sa.Column("email", sa.String, nullable=False),
        )
        gyms = sa.Table(
            "gyms",
            metadata,
            sa.Column("gym_id", sa.String, primary_key=True),
            sa.Column("contact_email", sa.String),
        )
        payments = sa.Table(
            "payments",
            metadata,
            sa.Column("payment_id", sa.String, primary_key=True),
            sa.Column("provider", sa.String, nullable=False),
        )

        with engine.begin() as connection:
            metadata.create_all(connection)
            connection.execute(
                users.insert(),
                [
                    {"user_id": "demo-user", "email": "demo@seed.example.com"},
                    {"user_id": "real-user", "email": "real@example.com"},
                ],
            )
            connection.execute(
                gyms.insert(),
                [
                    {"gym_id": "demo-gym", "contact_email": "gym@seed.example.com"},
                    {"gym_id": "real-gym", "contact_email": "gym@example.com"},
                ],
            )
            connection.execute(
                payments.insert(),
                [
                    {"payment_id": "demo-payment", "provider": "demo"},
                    {"payment_id": "real-payment", "provider": "paystack"},
                ],
            )
            with Operations.context(MigrationContext.configure(connection)):
                migration._ensure_demo_flags()
                migration._ensure_demo_flags()

            self.assertEqual(
                connection.execute(sa.text("SELECT is_demo FROM users ORDER BY user_id")).scalars().all(),
                [True, False],
            )
            self.assertEqual(
                connection.execute(sa.text("SELECT is_demo FROM gyms ORDER BY gym_id")).scalars().all(),
                [True, False],
            )
            self.assertEqual(
                connection.execute(sa.text("SELECT is_demo FROM payments ORDER BY payment_id")).scalars().all(),
                [True, False],
            )

        engine.dispose()


if __name__ == "__main__":
    unittest.main()
