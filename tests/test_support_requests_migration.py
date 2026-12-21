import importlib.util
from pathlib import Path

import sqlalchemy as sa
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext


MIGRATION_FILE = (
    Path(__file__).resolve().parents[1]
    / "alembic"
    / "versions"
    / "e20a7f4b6c91_add_support_requests.py"
)


def load_migration():
    spec = importlib.util.spec_from_file_location("support_requests_migration", MIGRATION_FILE)
    if spec is None or spec.loader is None:
        raise RuntimeError("Unable to load support requests migration.")
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    return migration


def test_support_requests_migration_preserves_existing_account_and_payment_data():
    migration = load_migration()
    engine = sa.create_engine("sqlite://")
    metadata = sa.MetaData()
    users = sa.Table(
        "users",
        metadata,
        sa.Column("user_id", sa.String, primary_key=True),
    )
    payments = sa.Table(
        "payments",
        metadata,
        sa.Column("payment_id", sa.String, primary_key=True),
        sa.Column("user_id", sa.String, sa.ForeignKey("users.user_id"), nullable=False),
        sa.Column("status", sa.String, nullable=False),
    )
    memberships = sa.Table(
        "gym_memberships",
        metadata,
        sa.Column("membership_id", sa.String, primary_key=True),
        sa.Column("user_id", sa.String, sa.ForeignKey("users.user_id"), nullable=False),
        sa.Column("status", sa.String, nullable=False),
    )

    with engine.begin() as connection:
        metadata.create_all(connection)
        connection.execute(users.insert(), [{"user_id": "member-1"}])
        connection.execute(
            payments.insert(),
            [{"payment_id": "payment-1", "user_id": "member-1", "status": "captured"}],
        )
        connection.execute(
            memberships.insert(),
            [{"membership_id": "membership-1", "user_id": "member-1", "status": "active"}],
        )
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()

        assert connection.execute(
            sa.text("SELECT payment_id, status FROM payments")
        ).fetchone() == ("payment-1", "captured")
        assert connection.execute(
            sa.text("SELECT membership_id, status FROM gym_memberships")
        ).fetchone() == ("membership-1", "active")
        assert connection.execute(
            sa.text("SELECT COUNT(*) FROM support_requests")
        ).scalar_one() == 0

    engine.dispose()
