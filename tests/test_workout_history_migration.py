import importlib.util
from pathlib import Path

import sqlalchemy as sa
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext


MIGRATION_FILE = (
    Path(__file__).resolve().parents[1]
    / "alembic"
    / "versions"
    / "8c4d2f6a1b90_add_member_workout_history.py"
)


def load_migration():
    spec = importlib.util.spec_from_file_location("workout_history_migration", MIGRATION_FILE)
    if spec is None or spec.loader is None:
        raise RuntimeError("Unable to load workout history migration.")
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    return migration


def test_additive_workout_history_migration_preserves_existing_member_data():
    migration = load_migration()
    engine = sa.create_engine("sqlite://")
    metadata = sa.MetaData()
    users = sa.Table(
        "users",
        metadata,
        sa.Column("user_id", sa.String, primary_key=True),
    )
    with engine.begin() as connection:
        metadata.create_all(connection)
        connection.execute(users.insert(), {"user_id": "existing-member"})
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()
        assert connection.execute(sa.text("SELECT user_id FROM users")).scalar_one() == "existing-member"
        assert connection.execute(sa.text("SELECT COUNT(*) FROM workout_history")).scalar_one() == 0
    engine.dispose()
