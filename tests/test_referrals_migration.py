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
    / "5a7d2c9e8f41_add_gym_referrals_and_refunds.py"
)


def load_migration():
    spec = importlib.util.spec_from_file_location("gym_referrals_migration", MIGRATION_FILE)
    if spec is None or spec.loader is None:
        raise RuntimeError("Unable to load referrals migration.")
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    return migration


class ReferralsMigrationTests(unittest.TestCase):
    def test_additive_migration_preserves_existing_payment_and_membership_rows(self):
        migration = load_migration()
        engine = sa.create_engine("sqlite://")
        metadata = sa.MetaData()
        sa.Table(
            "users",
            metadata,
            sa.Column("user_id", sa.String, primary_key=True),
        )
        sa.Table(
            "gyms",
            metadata,
            sa.Column("gym_id", sa.String, primary_key=True),
        )
        payments = sa.Table(
            "payments",
            metadata,
            sa.Column("payment_id", sa.String, primary_key=True),
        )
        memberships = sa.Table(
            "gym_memberships",
            metadata,
            sa.Column("membership_id", sa.String, primary_key=True),
            sa.Column("payment_id", sa.String),
        )

        with engine.begin() as connection:
            metadata.create_all(connection)
            connection.execute(sa.text("INSERT INTO users (user_id) VALUES ('member-1'), ('owner-1')"))
            connection.execute(sa.text("INSERT INTO gyms (gym_id) VALUES ('gym-1')"))
            connection.execute(sa.text("INSERT INTO payments (payment_id) VALUES ('payment-1')"))
            connection.execute(
                memberships.insert(),
                {"membership_id": "membership-1", "payment_id": "payment-1"},
            )
            with Operations.context(MigrationContext.configure(connection)):
                migration.upgrade()

            self.assertEqual(
                connection.execute(sa.text("SELECT payment_id FROM payments")).scalar_one(),
                "payment-1",
            )
            self.assertEqual(
                connection.execute(sa.text("SELECT payment_id FROM gym_memberships")).scalar_one(),
                "payment-1",
            )
            self.assertEqual(
                connection.execute(sa.text("SELECT COUNT(*) FROM payment_refunds")).scalar_one(),
                0,
            )

        engine.dispose()


if __name__ == "__main__":
    unittest.main()
