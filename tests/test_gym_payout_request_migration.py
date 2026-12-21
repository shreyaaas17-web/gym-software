import importlib.util
from pathlib import Path

import sqlalchemy as sa
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext


MIGRATION_FILE = (
    Path(__file__).resolve().parents[1]
    / "alembic"
    / "versions"
    / "d94e6f2a1c30_add_record_only_gym_payout_requests.py"
)


def load_migration():
    spec = importlib.util.spec_from_file_location("gym_payout_request_migration", MIGRATION_FILE)
    if spec is None or spec.loader is None:
        raise RuntimeError("Unable to load gym payout request migration.")
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    return migration


def test_payout_request_migration_preserves_existing_gym_staff_and_payout_rows():
    migration = load_migration()
    engine = sa.create_engine("sqlite://")
    metadata = sa.MetaData()
    users = sa.Table(
        "users",
        metadata,
        sa.Column("user_id", sa.String, primary_key=True),
    )
    gyms = sa.Table(
        "gyms",
        metadata,
        sa.Column("gym_id", sa.String, primary_key=True),
        sa.Column("owner_id", sa.String, sa.ForeignKey("users.user_id"), nullable=False),
    )
    payouts = sa.Table(
        "payouts",
        metadata,
        sa.Column("payout_id", sa.String, primary_key=True),
        sa.Column("gym_id", sa.String, sa.ForeignKey("gyms.gym_id"), nullable=False),
        sa.Column("amount", sa.DECIMAL(12, 2), nullable=False),
    )
    staff = sa.Table(
        "gym_staff",
        metadata,
        sa.Column("staff_id", sa.String, primary_key=True),
        sa.Column("gym_id", sa.String, sa.ForeignKey("gyms.gym_id"), nullable=False),
        sa.Column("user_id", sa.String, sa.ForeignKey("users.user_id"), nullable=False),
    )

    with engine.begin() as connection:
        metadata.create_all(connection)
        connection.execute(users.insert(), [{"user_id": "owner-1"}, {"user_id": "staff-1"}])
        connection.execute(gyms.insert(), [{"gym_id": "gym-1", "owner_id": "owner-1"}])
        connection.execute(
            payouts.insert(),
            [{"payout_id": "legacy-payout", "gym_id": "gym-1", "amount": 125}],
        )
        connection.execute(
            staff.insert(),
            [{"staff_id": "legacy-staff", "gym_id": "gym-1", "user_id": "staff-1"}],
        )
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()

        assert connection.execute(
            sa.text("SELECT payout_id, amount FROM payouts")
        ).fetchone() == ("legacy-payout", 125)
        assert connection.execute(
            sa.text("SELECT staff_id, user_id FROM gym_staff")
        ).fetchone() == ("legacy-staff", "staff-1")
        assert connection.execute(
            sa.text("SELECT COUNT(*) FROM gym_payout_requests")
        ).scalar_one() == 0

    engine.dispose()
