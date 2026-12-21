"""add referral credit expiry

Revision ID: c83d5e1a9b70
Revises: b02f6e8a4c91
Create Date: 2026-12-21 18:20:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = "c83d5e1a9b70"
down_revision = "b02f6e8a4c91"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("gym_referral_programs") as batch_op:
        batch_op.add_column(
            sa.Column(
                "credit_expiry_days",
                sa.Integer(),
                server_default="90",
                nullable=False,
            )
        )
        batch_op.create_check_constraint(
            "ck_gym_referral_credit_expiry_days",
            "credit_expiry_days BETWEEN 1 AND 90",
        )

    with op.batch_alter_table("gym_referral_credit_ledger") as batch_op:
        batch_op.drop_constraint("ck_gym_referral_ledger_type", type_="check")
        batch_op.create_check_constraint(
            "ck_gym_referral_ledger_type",
            "entry_type IN ('earned', 'spent', 'earned_reversed', 'spent_restored', 'late_debit', 'expired')",
        )
        batch_op.add_column(sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("expiry_processed_at", sa.DateTime(timezone=True), nullable=True))

    connection = op.get_bind()
    if connection.dialect.name == "sqlite":
        op.execute(
            sa.text(
                "UPDATE gym_referral_credit_ledger "
                "SET expires_at = datetime(created_at, '+90 days') "
                "WHERE entry_type IN ('earned', 'spent_restored') AND expires_at IS NULL"
            )
        )
    else:
        op.execute(
            sa.text(
                "UPDATE gym_referral_credit_ledger "
                "SET expires_at = created_at + INTERVAL '90 days' "
                "WHERE entry_type IN ('earned', 'spent_restored') AND expires_at IS NULL"
            )
        )


def downgrade():
    with op.batch_alter_table("gym_referral_credit_ledger") as batch_op:
        batch_op.drop_column("expiry_processed_at")
        batch_op.drop_column("expires_at")
        batch_op.drop_constraint("ck_gym_referral_ledger_type", type_="check")
        batch_op.create_check_constraint(
            "ck_gym_referral_ledger_type",
            "entry_type IN ('earned', 'spent', 'earned_reversed', 'spent_restored', 'late_debit')",
        )
    with op.batch_alter_table("gym_referral_programs") as batch_op:
        batch_op.drop_constraint("ck_gym_referral_credit_expiry_days", type_="check")
        batch_op.drop_column("credit_expiry_days")
