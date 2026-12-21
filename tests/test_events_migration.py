import importlib.util
from pathlib import Path

import sqlalchemy as sa
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext


MIGRATION_FILE = (
    Path(__file__).resolve().parents[1]
    / "alembic"
    / "versions"
    / "6f5a21c8d903_add_gym_events_and_registrations.py"
)


def load_migration():
    spec = importlib.util.spec_from_file_location("gym_events_migration", MIGRATION_FILE)
    if spec is None or spec.loader is None:
        raise RuntimeError("Unable to load events migration.")
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    return migration


def test_additive_events_migration_preserves_existing_payment_records():
    migration = load_migration()
    engine = sa.create_engine("sqlite://")
    metadata = sa.MetaData()
    sa.Table("users", metadata, sa.Column("user_id", sa.String, primary_key=True))
    sa.Table("gyms", metadata, sa.Column("gym_id", sa.String, primary_key=True))
    payments = sa.Table(
        "payments",
        metadata,
        sa.Column("payment_id", sa.String, primary_key=True),
    )
    with engine.begin() as connection:
        metadata.create_all(connection)
        connection.execute(sa.text("INSERT INTO users (user_id) VALUES ('member-1')"))
        connection.execute(sa.text("INSERT INTO gyms (gym_id) VALUES ('gym-1')"))
        connection.execute(payments.insert(), {"payment_id": "payment-1"})
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()
        assert connection.execute(sa.text("SELECT payment_id FROM payments")).scalar_one() == "payment-1"
        assert connection.execute(sa.text("SELECT COUNT(*) FROM gym_events")).scalar_one() == 0
    engine.dispose()
