"""add membership cancellation timestamp

Revision ID: 7b6e2d4a9c10
Revises: 6f5a21c8d903
Create Date: 2026-12-21 17:20:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = "7b6e2d4a9c10"
down_revision = "6f5a21c8d903"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "gym_memberships",
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade():
    op.drop_column("gym_memberships", "cancelled_at")
