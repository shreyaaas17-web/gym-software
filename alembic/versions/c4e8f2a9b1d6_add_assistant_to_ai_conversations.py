"""add assistant type to AI conversations

Revision ID: c4e8f2a9b1d6
Revises: a8e1c4d2f6b9
Create Date: 2026-12-18 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = "c4e8f2a9b1d6"
down_revision = "a8e1c4d2f6b9"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "ai_conversations",
        sa.Column("assistant", sa.String(length=20), nullable=False, server_default="general"),
    )
    op.create_check_constraint(
        "ck_ai_conversations_assistant",
        "ai_conversations",
        "assistant IN ('general', 'diet', 'fitness', 'enquiries')",
    )


def downgrade():
    op.drop_constraint("ck_ai_conversations_assistant", "ai_conversations", type_="check")
    op.drop_column("ai_conversations", "assistant")
