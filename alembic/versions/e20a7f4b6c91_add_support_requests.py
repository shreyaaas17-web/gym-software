"""add support request workflow

Revision ID: e20a7f4b6c91
Revises: d94e6f2a1c30
Create Date: 2026-12-22 12:00:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = "e20a7f4b6c91"
down_revision = "d94e6f2a1c30"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "support_requests",
        sa.Column("request_id", sa.String(), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("subject", sa.String(length=160), nullable=False),
        sa.Column("category", sa.String(length=24), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="open", nullable=False),
        sa.Column("admin_response", sa.Text(), nullable=True),
        sa.Column("assigned_to", sa.String(), nullable=True),
        sa.Column("resolved_at", sa.TIMESTAMP(timezone=True), nullable=True),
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
        sa.CheckConstraint(
            "category IN ('account', 'membership', 'payment', 'gym', 'event', 'technical', 'other')",
            name="ck_support_requests_category",
        ),
        sa.CheckConstraint(
            "status IN ('open', 'in_progress', 'resolved', 'closed')",
            name="ck_support_requests_status",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["assigned_to"], ["users.user_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("request_id"),
    )
    op.create_index(
        "ix_support_requests_user_created",
        "support_requests",
        ["user_id", "created_at"],
    )
    op.create_index(
        "ix_support_requests_status_created",
        "support_requests",
        ["status", "created_at"],
    )


def downgrade():
    op.drop_index("ix_support_requests_status_created", table_name="support_requests")
    op.drop_index("ix_support_requests_user_created", table_name="support_requests")
    op.drop_table("support_requests")
