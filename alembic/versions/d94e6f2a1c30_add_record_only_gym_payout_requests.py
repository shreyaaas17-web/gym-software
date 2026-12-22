"""add record-only gym payout requests

Revision ID: d94e6f2a1c30
Revises: c83d5e1a9b70
Create Date: 2026-12-21 19:10:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = "d94e6f2a1c30"
down_revision = "c83d5e1a9b70"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "gym_payout_requests",
        sa.Column("request_id", sa.String(), nullable=False),
        sa.Column("gym_id", sa.String(), nullable=False),
        sa.Column("requested_by", sa.String(), nullable=False),
        sa.Column("amount", sa.DECIMAL(12, 2), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=16), server_default="pending", nullable=False),
        sa.Column("decision_by", sa.String(), nullable=True),
        sa.Column("decision_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("decision_note", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint("amount > 0", name="ck_gym_payout_requests_amount_positive"),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')",
            name="ck_gym_payout_requests_status",
        ),
        sa.ForeignKeyConstraint(["gym_id"], ["gyms.gym_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["requested_by"], ["users.user_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["decision_by"], ["users.user_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("request_id"),
    )
    op.create_index(
        "ix_gym_payout_requests_gym_status",
        "gym_payout_requests",
        ["gym_id", "status", "created_at"],
    )
    op.create_index(
        "ix_gym_payout_requests_status_created",
        "gym_payout_requests",
        ["status", "created_at"],
    )


def downgrade():
    op.drop_index("ix_gym_payout_requests_status_created", table_name="gym_payout_requests")
    op.drop_index("ix_gym_payout_requests_gym_status", table_name="gym_payout_requests")
    op.drop_table("gym_payout_requests")
