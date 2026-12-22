import importlib.util
from datetime import datetime
from pathlib import Path

import sqlalchemy as sa
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext


MIGRATION_FILE = (
    Path(__file__).resolve().parents[1]
    / "alembic"
    / "versions"
    / "b02f6e8a4c91_add_event_ticket_reservations.py"
)


def load_migration():
    spec = importlib.util.spec_from_file_location("event_ticket_reservations_migration", MIGRATION_FILE)
    if spec is None or spec.loader is None:
        raise RuntimeError("Unable to load event ticket reservation migration.")
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    return migration


def test_additive_event_reservation_migration_preserves_existing_registrations():
    migration = load_migration()
    engine = sa.create_engine("sqlite://")
    metadata = sa.MetaData()
    sa.Table("gym_events", metadata, sa.Column("event_id", sa.String, primary_key=True))
    registrations = sa.Table(
        "gym_event_registrations",
        metadata,
        sa.Column("registration_id", sa.String, primary_key=True),
        sa.Column("event_id", sa.String, nullable=False),
        sa.Column("user_id", sa.String, nullable=False),
        sa.Column("payment_id", sa.String, nullable=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("checked_in_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("checked_in_by", sa.String, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('reserved', 'confirmed')",
            name="ck_gym_event_registrations_status",
        ),
    )
    with engine.begin() as connection:
        metadata.create_all(connection)
        connection.execute(
            registrations.insert(),
            [
                {
                    "registration_id": "old-reserved",
                    "event_id": "event-1",
                    "user_id": "member-1",
                    "payment_id": "payment-1",
                    "status": "reserved",
                    "created_at": datetime(2026, 1, 1, 12, 0),
                },
                {
                    "registration_id": "old-confirmed",
                    "event_id": "event-1",
                    "user_id": "member-2",
                    "payment_id": None,
                    "status": "confirmed",
                    "created_at": datetime(2026, 1, 1, 12, 5),
                },
            ],
        )
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()

        assert connection.execute(
            sa.text(
                "SELECT registration_id, status, reserved_until "
                "FROM gym_event_registrations ORDER BY registration_id"
            )
        ).all() == [
            ("old-confirmed", "confirmed", None),
            ("old-reserved", "reserved", "2026-01-01 12:30:00"),
        ]
    engine.dispose()
