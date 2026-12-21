"""add subscription invoices

Revision ID: 4c74b9a2c6e1
Revises: 9596c288872f
Create Date: 2026-12-21 11:10:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = "4c74b9a2c6e1"
down_revision = "9596c288872f"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "invoices",
        sa.Column("invoice_id", sa.String(), nullable=False),
        sa.Column("invoice_number", sa.String(length=40), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("payment_id", sa.String(), nullable=False),
        sa.Column("billed_to_name", sa.String(length=255), nullable=False),
        sa.Column("billed_to_email", sa.String(length=254), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=False),
        sa.Column("amount", sa.DECIMAL(precision=12, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=3), server_default="GHS", nullable=False),
        sa.Column("issued_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("is_demo", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.CheckConstraint("amount >= 0", name="ck_invoices_amount_nonnegative"),
        sa.ForeignKeyConstraint(["payment_id"], ["payments.payment_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("invoice_id"),
        sa.UniqueConstraint("invoice_number"),
        sa.UniqueConstraint("payment_id"),
    )


def downgrade():
    op.drop_table("invoices")
