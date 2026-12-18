"""add gym leads

Revision ID: a8e1c4d2f6b9
Revises: f1a7d85c93b2
Create Date: 2026-12-17 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = "a8e1c4d2f6b9"
down_revision = "f1a7d85c93b2"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "gym_leads",
        sa.Column("lead_id", sa.String(), nullable=False),
        sa.Column("gym_id", sa.String(), nullable=False),
        sa.Column("created_by", sa.String(), nullable=True),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=True),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="new"),
        sa.Column("source", sa.String(length=24), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.TIMESTAMP(), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint(
            "status IN ('new', 'contacted', 'trial', 'converted', 'lost')",
            name="ck_gym_leads_status",
        ),
        sa.CheckConstraint(
            "source IN ('public_form', 'owner_manual')",
            name="ck_gym_leads_source",
        ),
        sa.ForeignKeyConstraint(["created_by"], ["users.user_id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["gym_id"], ["gyms.gym_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("lead_id"),
    )
    op.create_index(
        "ix_gym_leads_gym_status_created",
        "gym_leads",
        ["gym_id", "status", "created_at"],
    )


def downgrade():
    op.drop_index("ix_gym_leads_gym_status_created", table_name="gym_leads")
    op.drop_table("gym_leads")
