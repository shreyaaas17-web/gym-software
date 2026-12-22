"""add gym events and limited ticket registrations

Revision ID: 6f5a21c8d903
Revises: 5a7d2c9e8f41
Create Date: 2026-12-21 17:00:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = "6f5a21c8d903"
down_revision = "5a7d2c9e8f41"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "gym_events",
        sa.Column("event_id", sa.String(), nullable=False),
        sa.Column("gym_id", sa.String(), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ticket_capacity", sa.Integer(), nullable=False),
        sa.Column("tickets_claimed", sa.Integer(), server_default="0", nullable=False),
        sa.Column("ticket_price", sa.Numeric(12, 2), server_default="0", nullable=False),
        sa.Column("status", sa.String(length=16), server_default="published", nullable=False),
        sa.Column("is_demo", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("ticket_capacity > 0", name="ck_gym_events_capacity_positive"),
        sa.CheckConstraint(
            "tickets_claimed >= 0 AND tickets_claimed <= ticket_capacity",
            name="ck_gym_events_claimed_capacity",
        ),
        sa.CheckConstraint("ticket_price >= 0", name="ck_gym_events_price_nonnegative"),
        sa.CheckConstraint("status IN ('published', 'cancelled')", name="ck_gym_events_status"),
        sa.ForeignKeyConstraint(["gym_id"], ["gyms.gym_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("event_id"),
    )
    op.create_index("ix_gym_events_status_starts_at", "gym_events", ["status", "starts_at"])

    op.create_table(
        "gym_event_registrations",
        sa.Column("registration_id", sa.String(), nullable=False),
        sa.Column("event_id", sa.String(), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("payment_id", sa.String(), nullable=True),
        sa.Column("status", sa.String(length=16), server_default="reserved", nullable=False),
        sa.Column("checked_in_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("checked_in_by", sa.String(), nullable=True),
        sa.Column("is_demo", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "status IN ('reserved', 'confirmed')",
            name="ck_gym_event_registrations_status",
        ),
        sa.ForeignKeyConstraint(["event_id"], ["gym_events.event_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["payment_id"], ["payments.payment_id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["checked_in_by"], ["users.user_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("registration_id"),
        sa.UniqueConstraint("event_id", "user_id", name="uq_gym_event_registration_member"),
        sa.UniqueConstraint("payment_id", name="uq_gym_event_registration_payment"),
    )
    op.create_index(
        "ix_gym_event_registrations_event_status",
        "gym_event_registrations",
        ["event_id", "status"],
    )


def downgrade():
    op.drop_index("ix_gym_event_registrations_event_status", table_name="gym_event_registrations")
    op.drop_table("gym_event_registrations")
    op.drop_index("ix_gym_events_status_starts_at", table_name="gym_events")
    op.drop_table("gym_events")
