"""add member workout history

Revision ID: 8c4d2f6a1b90
Revises: 7b6e2d4a9c10
Create Date: 2026-12-21 17:45:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = "8c4d2f6a1b90"
down_revision = "7b6e2d4a9c10"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "workout_history",
        sa.Column("history_id", sa.String(), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("experience_level", sa.String(length=16), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "experience_level IN ('beginner', 'intermediate', 'advanced')",
            name="ck_workout_history_experience",
        ),
        sa.CheckConstraint(
            "duration_minutes BETWEEN 1 AND 300",
            name="ck_workout_history_duration",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("history_id"),
    )
    op.create_index(
        "ix_workout_history_user_completed",
        "workout_history",
        ["user_id", "completed_at"],
    )


def downgrade():
    op.drop_index("ix_workout_history_user_completed", table_name="workout_history")
    op.drop_table("workout_history")
