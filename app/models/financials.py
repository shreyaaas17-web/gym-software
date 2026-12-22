from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    DECIMAL,
    Column,
    String,
    ForeignKey,
    Enum,
    CheckConstraint,
    TIMESTAMP,
    Integer,
    Boolean,
    JSON,
    Index,
    text,
    Text,
    UniqueConstraint,
)
from uuid import uuid4
from sqlalchemy import func
from app.core.database import Base
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import expression
from app.models.types import TIMESTAMP

from app.core.model_mixins import DemoDataMixin

class SubscriptionTier(Base, DemoDataMixin):
    """Definition of subscription tiers (for users and gyms)"""
    __tablename__ = "subscription_tiers"
    
    tier_id = Column(String, primary_key=True, default=lambda: str(uuid4()))
    tier_name = Column(String, nullable=False, unique=True)
    tier_type = Column(
        Enum("user", "gym", name="subscription_tier_types"),
        nullable=False
    )
    price_monthly = Column(DECIMAL(12, 2), nullable=False)
    price_yearly = Column(DECIMAL(12, 2), nullable=True)
    features = Column(JSON, nullable=False, server_default=expression.text("'[]'::jsonb"))
    is_active = Column(Boolean, default=True)
    display_order = Column(Integer, default=0)
    duration_days = Column(Integer, nullable=False, default=30)
    created_at = Column(TIMESTAMP, server_default=func.now(), nullable=False)
    updated_at = Column(TIMESTAMP, server_default=func.now(), onupdate=func.now(), nullable=False)
    
    # Relationships
    users = relationship("User", foreign_keys="User.current_subscription_tier_id", back_populates="subscription_tier")
    


class Subscription(Base, DemoDataMixin):
    __tablename__ = "subscriptions"

    subscription_id = Column(String, primary_key=True, default=lambda: str(uuid4()))
    user_id = Column(String, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False)
    
    tier_id = Column(String, ForeignKey("subscription_tiers.tier_id", ondelete="SET NULL"), nullable=True)
    plan_name = Column(String, nullable=False)
    status = Column(
        Enum("pending", "active", "past_due", "cancelled", name="subscription_statuses"),
        nullable=False,
        server_default="pending",
    )
    provider = Column(String, nullable=False, default="paystack")
    current_period_start = Column(TIMESTAMP, nullable=True)
    current_period_end = Column(TIMESTAMP, nullable=True)
    cancel_at_period_end = Column(Boolean, default=False, nullable=False)

    created_at = Column(TIMESTAMP, server_default=func.now(), nullable=False)
    updated_at = Column(TIMESTAMP, server_default=func.now(), onupdate=func.now(), nullable=False)

    __table_args__ = (
        Index(
            "ix_subscriptions_user_status_unique",
            "user_id",
            unique=True,
            postgresql_where=text("status IN ('active','pending')")
        ),
    )

    # Relationships
    user = relationship("User")
    tier = relationship("SubscriptionTier", foreign_keys=[tier_id])
    payments = relationship("Payment", back_populates="subscription")

class Payment(Base, DemoDataMixin):
    __tablename__ = "payments"

    payment_id = Column(String, primary_key=True, default=lambda: str(uuid4()))
    user_id = Column(String, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False)
    subscription_id = Column(String, ForeignKey("subscriptions.subscription_id", ondelete="SET NULL"), nullable=True)
    
    # For gym payouts, link to gym
    gym_id = Column(String, ForeignKey("gyms.gym_id", ondelete="SET NULL"), nullable=True)

    amount = Column(DECIMAL(12, 2), nullable=False)
    fee = Column(DECIMAL(12, 2), default=0, nullable=False)
    net_amount = Column(DECIMAL(12, 2), nullable=False)  # amount - fee
    status = Column(
        Enum("pending", "succeeded", "failed", "refunded", name="payment_statuses"),
        nullable=False,
        server_default="pending",
    )
    
    payment_type = Column(
        Enum("subscription", "checkin", "product", "other", name="payment_types"),
        nullable=False,
        server_default="subscription"
    )
    
    provider = Column(String, nullable=False, default="paystack")
    provider_payment_id = Column(String, nullable=True)
    receipt_url = Column(String, nullable=True)
    payment_metadata = Column(JSON, server_default=expression.text("'{}'::jsonb"))
    
    created_at = Column(TIMESTAMP, server_default=func.now(), nullable=False)
    updated_at = Column(TIMESTAMP, server_default=func.now(), onupdate=func.now(), nullable=False)

    succeeded_at = Column(TIMESTAMP, nullable=True)
    failed_at = Column(TIMESTAMP, nullable=True)
    failure_code = Column(Text, nullable=True)
    raw_provider_payload = Column(JSON, nullable=True)

    __table_args__ = (
        Index("ix_payments_user_subscription_status", "user_id", "subscription_id", "status"),
        Index("ix_payments_gym_status", "gym_id", "status"),
    )
    
    # Relationships
    user = relationship("User")
    subscription = relationship("Subscription", back_populates="payments")
    gym = relationship("Gym")
    payout = relationship("Payout", uselist=False, back_populates="payment")


class Invoice(Base, DemoDataMixin):
    """Immutable member invoice issued after a subscription payment succeeds."""

    __tablename__ = "invoices"

    invoice_id = Column(String, primary_key=True, default=lambda: str(uuid4()))
    invoice_number = Column(String(40), nullable=False, unique=True)
    user_id = Column(String, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False)
    payment_id = Column(
        String,
        ForeignKey("payments.payment_id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    billed_to_name = Column(String(255), nullable=False)
    billed_to_email = Column(String(254), nullable=False)
    description = Column(String(255), nullable=False)
    amount = Column(DECIMAL(12, 2), nullable=False)
    currency = Column(String(3), nullable=False, server_default="GHS")
    issued_at = Column(TIMESTAMP, nullable=False, server_default=func.now())
    created_at = Column(TIMESTAMP, nullable=False, server_default=func.now())

    __table_args__ = (
        CheckConstraint("amount >= 0", name="ck_invoices_amount_nonnegative"),
    )


class PaymentReconciliationEvent(Base):
    """Audit queue for provider events that don't map to a local payment record."""
    __tablename__ = "payment_reconciliation_events"

    reconciliation_event_id = Column(String, primary_key=True, default=lambda: str(uuid4()))
    provider = Column(String, nullable=False, server_default="paystack")
    provider_event = Column(String, nullable=False)
    provider_event_id = Column(String, nullable=True)
    reference = Column(String, nullable=False)
    status = Column(
        Enum("open", "flagged", "resolved", "ignored", name="reconciliation_event_statuses"),
        nullable=False,
        server_default="open",
    )
    payload = Column(JSON, nullable=False, server_default=expression.text("'{}'::jsonb"))
    notes = Column(Text, nullable=True)
    created_at = Column(TIMESTAMP, server_default=func.now(), nullable=False)
    updated_at = Column(TIMESTAMP, server_default=func.now(), onupdate=func.now(), nullable=False)

    __table_args__ = (
        Index("ix_reconciliation_reference_status", "reference", "status"),
        UniqueConstraint(
            "provider",
            "provider_event",
            "reference",
            name="uq_reconciliation_provider_event_reference",
        ),
    )


class Payout(Base):
    __tablename__ = "payouts"
    
    payout_id = Column(String, primary_key=True, default=lambda: str(uuid4()))
    gym_id = Column(String, ForeignKey("gyms.gym_id", ondelete="CASCADE"), nullable=False)
    
    # Payment that generated this earnings (if from a specific subscription)
    payment_id = Column(String, ForeignKey("payments.payment_id", ondelete="SET NULL"), nullable=True)
    
    amount = Column(DECIMAL(12, 2), nullable=False)  # Amount being paid to gym
    fee = Column(DECIMAL(12, 2), default=0, nullable=False)  # Paystack transfer fee
    net_amount = Column(DECIMAL(12, 2), nullable=False)  # amount - fee (what gym actually gets)
    
    status = Column(
        Enum("pending", "processing", "completed", "failed", "cancelled", name="payout_statuses"),
        nullable=False,
        server_default="pending"
    )
    
    # Who initiated/approved
    initiated_by = Column(String, ForeignKey("users.user_id"), nullable=False)
    approved_by = Column(String, ForeignKey("users.user_id"), nullable=True)
    approved_at = Column(TIMESTAMP, nullable=True)
    
    # Paystack tracking
    provider = Column(String, nullable=False, default="paystack")
    recipient_code = Column(String, nullable=False)  # From gym's saved payout method
    transfer_reference = Column(String, nullable=True)  # Paystack transfer_code
    provider_transfer_id = Column(String, nullable=True)  # Paystack's internal ID
    
    # Results
    processed_date = Column(TIMESTAMP, nullable=True)
    completed_date = Column(TIMESTAMP, nullable=True)
    failure_reason = Column(Text, nullable=True)
    
    # Metadata for audit
    payout_metadata = Column(JSON, server_default=expression.text("'{}'::jsonb"))
    
    created_at = Column(TIMESTAMP, server_default=func.now(), nullable=False)
    updated_at = Column(TIMESTAMP, server_default=func.now(), onupdate=func.now(), nullable=False)
    
    # Relationships
    gym = relationship("Gym", back_populates="payouts")
    initiator = relationship("User", foreign_keys=[initiated_by])
    approver = relationship("User", foreign_keys=[approved_by])
    payment = relationship("Payment", back_populates="payout")

        
class GymPayoutRequest(Base):
    """Audit record for a gym payout request; approval never initiates a transfer."""

    __tablename__ = "gym_payout_requests"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_gym_payout_requests_amount_positive"),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')",
            name="ck_gym_payout_requests_status",
        ),
        Index("ix_gym_payout_requests_gym_status", "gym_id", "status", "created_at"),
        Index("ix_gym_payout_requests_status_created", "status", "created_at"),
    )

    request_id: Mapped[str] = mapped_column(
        String, primary_key=True, default=lambda: str(uuid4())
    )
    gym_id: Mapped[str] = mapped_column(
        String, ForeignKey("gyms.gym_id", ondelete="CASCADE"), nullable=False
    )
    requested_by: Mapped[str] = mapped_column(
        String, ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    amount: Mapped[Decimal] = mapped_column(DECIMAL(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="pending")
    decision_by: Mapped[str | None] = mapped_column(
        String, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True
    )
    decision_at: Mapped[datetime | None] = mapped_column(TIMESTAMP, nullable=True)
    decision_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now(), onupdate=func.now(), nullable=False
    )


