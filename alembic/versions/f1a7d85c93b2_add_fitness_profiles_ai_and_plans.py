"""add fitness profiles, AI conversations, and saved plans

Revision ID: f1a7d85c93b2
Revises: 8e5ec459d1b5
Create Date: 2026-12-17 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = "f1a7d85c93b2"
down_revision = "8e5ec459d1b5"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "fitness_profiles",
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("goal", sa.String(length=32), nullable=False, server_default="general"),
        sa.Column("experience_level", sa.String(length=32), nullable=False, server_default="beginner"),
        sa.Column("days_per_week", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("session_minutes", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("location", sa.String(length=16), nullable=False, server_default="gym"),
        sa.Column("equipment", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("injuries", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("dietary_preferences", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("allergies", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column(
            "ai_data_sharing_consent",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("created_at", sa.TIMESTAMP(), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.TIMESTAMP(), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint(
            "goal IN ('strength', 'hypertrophy', 'fat_loss', 'endurance', 'general')",
            name="ck_fitness_profiles_goal",
        ),
        sa.CheckConstraint(
            "experience_level IN ('beginner', 'intermediate', 'advanced')",
            name="ck_fitness_profiles_experience",
        ),
        sa.CheckConstraint("days_per_week BETWEEN 2 AND 6", name="ck_fitness_profiles_days"),
        sa.CheckConstraint(
            "session_minutes BETWEEN 20 AND 120",
            name="ck_fitness_profiles_session_minutes",
        ),
        sa.CheckConstraint("location IN ('gym', 'home')", name="ck_fitness_profiles_location"),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.create_table(
        "ai_conversations",
        sa.Column("conversation_id", sa.String(), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False, server_default="New conversation"),
        sa.Column("created_at", sa.TIMESTAMP(), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.TIMESTAMP(), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("conversation_id"),
    )
    op.create_index(
        "ix_ai_conversations_user_updated",
        "ai_conversations",
        ["user_id", "updated_at"],
    )
    op.create_table(
        "ai_messages",
        sa.Column("message_id", sa.String(), nullable=False),
        sa.Column("conversation_id", sa.String(), nullable=False),
        sa.Column("role", sa.String(length=12), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint("role IN ('user', 'assistant')", name="ck_ai_messages_role"),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["ai_conversations.conversation_id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("message_id"),
    )
    op.create_index(
        "ix_ai_messages_conversation_created",
        "ai_messages",
        ["conversation_id", "created_at"],
    )
    op.create_table(
        "fitness_plans",
        sa.Column("plan_id", sa.String(), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("plan_type", sa.String(length=20), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("plan_data", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint("plan_type IN ('workout', 'diet')", name="ck_fitness_plans_type"),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("plan_id"),
    )
    op.create_index(
        "ix_fitness_plans_user_created",
        "fitness_plans",
        ["user_id", "created_at"],
    )


def downgrade():
    op.drop_index("ix_fitness_plans_user_created", table_name="fitness_plans")
    op.drop_table("fitness_plans")
    op.drop_index("ix_ai_messages_conversation_created", table_name="ai_messages")
    op.drop_table("ai_messages")
    op.drop_index("ix_ai_conversations_user_updated", table_name="ai_conversations")
    op.drop_table("ai_conversations")
    op.drop_table("fitness_profiles")
