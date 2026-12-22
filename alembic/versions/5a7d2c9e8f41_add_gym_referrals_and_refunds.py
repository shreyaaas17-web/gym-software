"""add gym referrals, credit ledger, and Razorpay refunds

Revision ID: 5a7d2c9e8f41
Revises: 41c7e9a2d613
Create Date: 2026-12-22 00:00:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = "5a7d2c9e8f41"
down_revision = "41c7e9a2d613"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "referral_identities",
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("referral_code", sa.String(length=16), nullable=False),
        sa.Column("is_demo", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
        sa.UniqueConstraint("referral_code"),
    )

    op.create_table(
        "gym_referral_programs",
        sa.Column("program_id", sa.String(), nullable=False),
        sa.Column("gym_id", sa.String(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("invitee_discount_type", sa.String(length=16), nullable=True),
        sa.Column("invitee_discount_value", sa.Integer(), server_default="0", nullable=False),
        sa.Column("referrer_credit_paise", sa.Integer(), server_default="0", nullable=False),
        sa.Column("is_demo", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "invitee_discount_type IS NULL OR invitee_discount_type IN ('percentage', 'fixed')",
            name="ck_gym_referral_program_discount_type",
        ),
        sa.CheckConstraint("invitee_discount_value >= 0", name="ck_gym_referral_discount_nonnegative"),
        sa.CheckConstraint("referrer_credit_paise >= 0", name="ck_gym_referral_credit_nonnegative"),
        sa.CheckConstraint(
            "invitee_discount_type != 'percentage' OR invitee_discount_value <= 10000",
            name="ck_gym_referral_percentage_max",
        ),
        sa.ForeignKeyConstraint(["gym_id"], ["gyms.gym_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("program_id"),
        sa.UniqueConstraint("gym_id"),
    )

    op.create_table(
        "gym_referral_attributions",
        sa.Column("attribution_id", sa.String(), nullable=False),
        sa.Column("gym_id", sa.String(), nullable=False),
        sa.Column("referrer_user_id", sa.String(), nullable=False),
        sa.Column("invitee_user_id", sa.String(), nullable=False),
        sa.Column("referral_code", sa.String(length=16), nullable=False),
        sa.Column("referrer_credit_paise", sa.Integer(), nullable=False),
        sa.Column("qualified_payment_id", sa.String(), nullable=True),
        sa.Column("qualified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reward_reversed_paise", sa.Integer(), server_default="0", nullable=False),
        sa.Column("is_demo", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("referrer_user_id != invitee_user_id", name="ck_gym_referral_not_self"),
        sa.CheckConstraint(
            "referrer_credit_paise >= 0 AND reward_reversed_paise >= 0 "
            "AND reward_reversed_paise <= referrer_credit_paise",
            name="ck_gym_referral_reward_amounts",
        ),
        sa.ForeignKeyConstraint(["gym_id"], ["gyms.gym_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["invitee_user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["qualified_payment_id"], ["payments.payment_id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["referrer_user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("attribution_id"),
        sa.UniqueConstraint("gym_id", "invitee_user_id", name="uq_gym_referral_invitee"),
        sa.UniqueConstraint("qualified_payment_id"),
    )
    op.create_index(
        "ix_gym_referral_referrer", "gym_referral_attributions", ["gym_id", "referrer_user_id"]
    )

    op.create_table(
        "gym_referral_credit_reservations",
        sa.Column("reservation_id", sa.String(), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("gym_id", sa.String(), nullable=False),
        sa.Column("payment_id", sa.String(), nullable=False),
        sa.Column("provider_order_id", sa.String(length=100), nullable=True),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="reserved", nullable=False),
        sa.Column("restored_paise", sa.Integer(), server_default="0", nullable=False),
        sa.Column("reserved_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("next_reconcile_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reconcile_lock_id", sa.String(length=64), nullable=True),
        sa.Column("reconcile_locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_demo", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("amount_paise > 0", name="ck_gym_referral_reservation_amount_positive"),
        sa.CheckConstraint(
            "status IN ('reserved', 'spent', 'released')", name="ck_gym_referral_reservation_status"
        ),
        sa.CheckConstraint(
            "restored_paise >= 0 AND restored_paise <= amount_paise",
            name="ck_gym_referral_reservation_restored",
        ),
        sa.ForeignKeyConstraint(["gym_id"], ["gyms.gym_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["payment_id"], ["payments.payment_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("reservation_id"),
        sa.UniqueConstraint("payment_id"),
    )
    op.create_index(
        "ix_gym_referral_reservations_reconcile",
        "gym_referral_credit_reservations",
        ["status", "reserved_until", "next_reconcile_at"],
    )

    op.create_table(
        "gym_referral_credit_ledger",
        sa.Column("ledger_id", sa.String(), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("gym_id", sa.String(), nullable=False),
        sa.Column("attribution_id", sa.String(), nullable=True),
        sa.Column("payment_id", sa.String(), nullable=True),
        sa.Column("entry_type", sa.String(length=24), nullable=False),
        sa.Column("amount_delta_paise", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=160), nullable=False),
        sa.Column("is_demo", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "entry_type IN ('earned', 'spent', 'earned_reversed', 'spent_restored', 'late_debit')",
            name="ck_gym_referral_ledger_type",
        ),
        sa.CheckConstraint("amount_delta_paise != 0", name="ck_gym_referral_ledger_nonzero"),
        sa.ForeignKeyConstraint(
            ["attribution_id"], ["gym_referral_attributions.attribution_id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["gym_id"], ["gyms.gym_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["payment_id"], ["payments.payment_id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("ledger_id"),
        sa.UniqueConstraint("idempotency_key"),
    )
    op.create_index(
        "ix_gym_referral_ledger_balance",
        "gym_referral_credit_ledger",
        ["user_id", "gym_id"],
    )

    op.create_table(
        "payment_refunds",
        sa.Column("refund_id", sa.String(), nullable=False),
        sa.Column("provider_refund_id", sa.String(length=100), nullable=False),
        sa.Column("payment_id", sa.String(), nullable=False),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("provider_event_id", sa.String(length=100), nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("amount_paise > 0", name="ck_payment_refund_amount_positive"),
        sa.CheckConstraint("currency = 'INR'", name="ck_payment_refund_currency_inr"),
        sa.CheckConstraint(
            "status IN ('created', 'processed', 'failed', 'review')",
            name="ck_payment_refund_status",
        ),
        sa.ForeignKeyConstraint(["payment_id"], ["payments.payment_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("refund_id"),
        sa.UniqueConstraint("provider_refund_id"),
    )
    op.create_index(
        "ix_payment_refunds_payment_status", "payment_refunds", ["payment_id", "status"]
    )


def downgrade():
    op.drop_index("ix_payment_refunds_payment_status", table_name="payment_refunds")
    op.drop_table("payment_refunds")
    op.drop_index("ix_gym_referral_ledger_balance", table_name="gym_referral_credit_ledger")
    op.drop_table("gym_referral_credit_ledger")
    op.drop_index(
        "ix_gym_referral_reservations_reconcile", table_name="gym_referral_credit_reservations"
    )
    op.drop_table("gym_referral_credit_reservations")
    op.drop_index("ix_gym_referral_referrer", table_name="gym_referral_attributions")
    op.drop_table("gym_referral_attributions")
    op.drop_table("gym_referral_programs")
    op.drop_table("referral_identities")
