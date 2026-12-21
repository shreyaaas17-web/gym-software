"""add member profiles

Revision ID: b7d3e5a1c9f2
Revises: a8e1c4d2f6b9
Create Date: 2026-12-21 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = "b7d3e5a1c9f2"
down_revision = "a8e1c4d2f6b9"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "member_profiles",
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("date_of_birth", sa.Date(), nullable=True),
        sa.Column("emergency_contact_name", sa.String(length=120), nullable=True),
        sa.Column("emergency_contact_phone", sa.String(length=32), nullable=True),
        sa.Column("terms_accepted_at", sa.TIMESTAMP(), nullable=True),
        sa.Column("onboarding_completed_at", sa.TIMESTAMP(), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )


def downgrade():
    op.drop_table("member_profiles")
