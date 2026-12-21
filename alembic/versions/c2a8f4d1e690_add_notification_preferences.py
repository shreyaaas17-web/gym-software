"""add notification preferences

Revision ID: c2a8f4d1e690
Revises: e7b6c4a9d2f1
Create Date: 2026-12-21 15:10:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = "c2a8f4d1e690"
down_revision = "e7b6c4a9d2f1"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "notification_preferences",
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("push_enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("email_enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )


def downgrade():
    op.drop_table("notification_preferences")
