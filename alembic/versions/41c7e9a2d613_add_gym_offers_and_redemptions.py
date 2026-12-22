"""add owner-funded gym offers and checkout reservations

Revision ID: 41c7e9a2d613
Revises: c2a8f4d1e690
Create Date: 2026-12-21 16:53:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = "41c7e9a2d613"
down_revision = "c2a8f4d1e690"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "gym_campaigns",
        sa.Column("campaign_id", sa.String(), nullable=False),
        sa.Column("gym_id", sa.String(), nullable=False),
        sa.Column("created_by", sa.String(), nullable=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("is_demo", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.user_id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["gym_id"], ["gyms.gym_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("campaign_id"),
    )
    op.create_index("ix_gym_campaigns_gym_active", "gym_campaigns", ["gym_id", "is_active"])

    op.create_table(
        "gym_offers",
        sa.Column("offer_id", sa.String(), nullable=False),
        sa.Column("campaign_id", sa.String(), nullable=False),
        sa.Column("gym_id", sa.String(), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("discount_type", sa.String(length=16), nullable=False),
        sa.Column("discount_value", sa.Integer(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("is_demo", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "discount_type IN ('percentage', 'fixed')", name="ck_gym_offers_discount_type"
        ),
        sa.CheckConstraint("discount_value > 0", name="ck_gym_offers_discount_value_positive"),
        sa.CheckConstraint(
            "discount_type != 'percentage' OR discount_value <= 10000",
            name="ck_gym_offers_percentage_max",
        ),
        sa.CheckConstraint("ends_at > starts_at", name="ck_gym_offers_dates"),
        sa.ForeignKeyConstraint(["campaign_id"], ["gym_campaigns.campaign_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["gym_id"], ["gyms.gym_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("offer_id"),
        sa.UniqueConstraint("gym_id", "code", name="uq_gym_offers_gym_code"),
    )
    op.create_index("ix_gym_offers_campaign_active", "gym_offers", ["campaign_id", "is_active"])

    op.create_table(
        "gym_offer_redemptions",
        sa.Column("redemption_id", sa.String(), nullable=False),
        sa.Column("offer_id", sa.String(), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("payment_id", sa.String(), nullable=True),
        sa.Column("provider_order_id", sa.String(length=100), nullable=True),
        sa.Column("status", sa.String(length=16), server_default="reserved", nullable=False),
        sa.Column("base_amount_paise", sa.Integer(), nullable=False),
        sa.Column("discount_paise", sa.Integer(), nullable=False),
        sa.Column("payable_paise", sa.Integer(), nullable=False),
        sa.Column("reserved_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_reconcile_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reconcile_lock_id", sa.String(length=64), nullable=True),
        sa.Column("reconcile_locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_demo", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "status IN ('reserved', 'redeemed', 'released')", name="ck_gym_offer_redemption_status"
        ),
        sa.CheckConstraint(
            "base_amount_paise > 0 AND discount_paise >= 0 AND payable_paise >= 100 "
            "AND base_amount_paise = discount_paise + payable_paise",
            name="ck_gym_offer_redemption_amounts",
        ),
        sa.ForeignKeyConstraint(["offer_id"], ["gym_offers.offer_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["payment_id"], ["payments.payment_id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("redemption_id"),
        sa.UniqueConstraint("offer_id", "user_id", name="uq_gym_offer_redemption_member"),
        sa.UniqueConstraint("payment_id"),
    )
    op.create_index(
        "ix_gym_offer_redemptions_reconcile",
        "gym_offer_redemptions",
        ["status", "reserved_until", "next_reconcile_at"],
    )
    op.create_index(
        "ix_gym_offer_redemptions_provider_order", "gym_offer_redemptions", ["provider_order_id"]
    )


def downgrade():
    op.drop_index("ix_gym_offer_redemptions_provider_order", table_name="gym_offer_redemptions")
    op.drop_index("ix_gym_offer_redemptions_reconcile", table_name="gym_offer_redemptions")
    op.drop_table("gym_offer_redemptions")
    op.drop_index("ix_gym_offers_campaign_active", table_name="gym_offers")
    op.drop_table("gym_offers")
    op.drop_index("ix_gym_campaigns_gym_active", table_name="gym_campaigns")
    op.drop_table("gym_campaigns")
