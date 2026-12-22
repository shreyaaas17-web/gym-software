"""add impulso modes, role scope, and gym scope to ai_conversations

Revision ID: f3b9c1d4e7a2
Revises: e20a7f4b6c91
Create Date: 2026-12-22 14:50:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = "f3b9c1d4e7a2"
down_revision = "e20a7f4b6c91"
branch_labels = None
depends_on = None

NEW_MODES = (
    "('lobby', 'kitchen', 'squat_rack', 'reception', "
    "'general', 'diet', 'fitness', 'enquiries')"
)
OLD_MODES = "('general', 'diet', 'fitness', 'enquiries')"


def upgrade():
    with op.batch_alter_table("ai_conversations") as batch_op:
        batch_op.drop_constraint("ck_ai_conversations_assistant", type_="check")
        batch_op.create_check_constraint(
            "ck_ai_conversations_assistant",
            f"assistant IN {NEW_MODES}",
        )
        batch_op.add_column(
            sa.Column(
                "role_scope",
                sa.String(length=20),
                nullable=False,
                server_default="gym_user",
            )
        )
        batch_op.create_check_constraint(
            "ck_ai_conversations_role_scope",
            "role_scope IN ('gym_user', 'gym_owner', 'admin')",
        )
        batch_op.add_column(
            sa.Column("gym_id", sa.String(), nullable=True)
        )
        batch_op.create_foreign_key(
            "fk_ai_conversations_gym_id",
            "gyms",
            ["gym_id"],
            ["gym_id"],
            ondelete="SET NULL",
        )


def downgrade():
    ai_conversations = sa.table(
        "ai_conversations",
        sa.column("assistant", sa.String),
    )
    op.execute(
        ai_conversations.update()
        .where(ai_conversations.c.assistant == "lobby")
        .values(assistant="general")
    )
    op.execute(
        ai_conversations.update()
        .where(ai_conversations.c.assistant == "kitchen")
        .values(assistant="diet")
    )
    op.execute(
        ai_conversations.update()
        .where(ai_conversations.c.assistant == "squat_rack")
        .values(assistant="fitness")
    )
    op.execute(
        ai_conversations.update()
        .where(ai_conversations.c.assistant == "reception")
        .values(assistant="enquiries")
    )

    with op.batch_alter_table("ai_conversations") as batch_op:
        batch_op.drop_constraint("fk_ai_conversations_gym_id", type_="foreignkey")
        batch_op.drop_column("gym_id")
        batch_op.drop_constraint("ck_ai_conversations_role_scope", type_="check")
        batch_op.drop_column("role_scope")
        batch_op.drop_constraint("ck_ai_conversations_assistant", type_="check")
        batch_op.create_check_constraint(
            "ck_ai_conversations_assistant",
            f"assistant IN {OLD_MODES}",
        )
