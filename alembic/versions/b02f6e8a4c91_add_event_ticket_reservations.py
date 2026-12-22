"""add timed event ticket reservations

Revision ID: b02f6e8a4c91
Revises: 8c4d2f6a1b90
Create Date: 2026-12-21 18:00:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = "b02f6e8a4c91"
down_revision = "8c4d2f6a1b90"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("gym_event_registrations") as batch_op:
        batch_op.drop_constraint("ck_gym_event_registrations_status", type_="check")
        batch_op.create_check_constraint(
            "ck_gym_event_registrations_status",
            "status IN ('reserved', 'confirmed', 'expired')",
        )
        batch_op.add_column(sa.Column("reserved_until", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("next_reconcile_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("reconcile_lock_id", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("reconcile_locked_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.create_index(
            "ix_gym_event_registrations_reconcile",
            ["status", "reserved_until", "next_reconcile_at"],
        )

    connection = op.get_bind()
    if connection.dialect.name == "sqlite":
        op.execute(
            sa.text(
                "UPDATE gym_event_registrations "
                "SET reserved_until = datetime(created_at, '+30 minutes') "
                "WHERE status = 'reserved'"
            )
        )
    else:
        op.execute(
            sa.text(
                "UPDATE gym_event_registrations "
                "SET reserved_until = created_at + INTERVAL '30 minutes' "
                "WHERE status = 'reserved'"
            )
        )


def downgrade():
    with op.batch_alter_table("gym_event_registrations") as batch_op:
        batch_op.drop_index("ix_gym_event_registrations_reconcile")
        batch_op.drop_column("reconcile_locked_at")
        batch_op.drop_column("reconcile_lock_id")
        batch_op.drop_column("next_reconcile_at")
        batch_op.drop_column("reserved_until")
        batch_op.drop_constraint("ck_gym_event_registrations_status", type_="check")
        batch_op.create_check_constraint(
            "ck_gym_event_registrations_status",
            "status IN ('reserved', 'confirmed')",
        )
