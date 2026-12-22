"""Gym referral programs, attribution, credit reservations, and refund records."""
from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.model_mixins import DemoDataMixin
from app.models.types import TIMESTAMP


class ReferralIdentity(Base, DemoDataMixin):
    __tablename__ = "referral_identities"

    user_id: Mapped[str] = mapped_column(
        String, ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True
    )
    referral_code: Mapped[str] = mapped_column(String(16), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP, nullable=False, server_default=func.now())


class GymReferralProgram(Base, DemoDataMixin):
    __tablename__ = "gym_referral_programs"

    program_id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    gym_id: Mapped[str] = mapped_column(
        String, ForeignKey("gyms.gym_id", ondelete="CASCADE"), nullable=False, unique=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    invitee_discount_type: Mapped[str | None] = mapped_column(String(16), nullable=True)
    invitee_discount_value: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    referrer_credit_paise: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    credit_expiry_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default="90")
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, nullable=False, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "invitee_discount_type IS NULL OR invitee_discount_type IN ('percentage', 'fixed')",
            name="ck_gym_referral_program_discount_type",
        ),
        CheckConstraint("invitee_discount_value >= 0", name="ck_gym_referral_discount_nonnegative"),
        CheckConstraint("referrer_credit_paise >= 0", name="ck_gym_referral_credit_nonnegative"),
        CheckConstraint(
            "credit_expiry_days BETWEEN 1 AND 90",
            name="ck_gym_referral_credit_expiry_days",
        ),
        CheckConstraint(
            "invitee_discount_type != 'percentage' OR invitee_discount_value <= 10000",
            name="ck_gym_referral_percentage_max",
        ),
    )


class GymReferralAttribution(Base, DemoDataMixin):
    __tablename__ = "gym_referral_attributions"

    attribution_id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    gym_id: Mapped[str] = mapped_column(
        String, ForeignKey("gyms.gym_id", ondelete="CASCADE"), nullable=False
    )
    referrer_user_id: Mapped[str] = mapped_column(
        String, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False
    )
    invitee_user_id: Mapped[str] = mapped_column(
        String, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False
    )
    referral_code: Mapped[str] = mapped_column(String(16), nullable=False)
    referrer_credit_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    qualified_payment_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("payments.payment_id", ondelete="SET NULL"), nullable=True, unique=True
    )
    qualified_at: Mapped[datetime | None] = mapped_column(TIMESTAMP, nullable=True)
    reward_reversed_paise: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP, nullable=False, server_default=func.now())

    __table_args__ = (
        CheckConstraint(
            "referrer_user_id != invitee_user_id", name="ck_gym_referral_not_self"
        ),
        CheckConstraint(
            "referrer_credit_paise >= 0 AND reward_reversed_paise >= 0 "
            "AND reward_reversed_paise <= referrer_credit_paise",
            name="ck_gym_referral_reward_amounts",
        ),
        UniqueConstraint("gym_id", "invitee_user_id", name="uq_gym_referral_invitee"),
        Index("ix_gym_referral_referrer", "gym_id", "referrer_user_id"),
    )


class GymReferralCreditReservation(Base, DemoDataMixin):
    __tablename__ = "gym_referral_credit_reservations"

    reservation_id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(
        String, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False
    )
    gym_id: Mapped[str] = mapped_column(
        String, ForeignKey("gyms.gym_id", ondelete="CASCADE"), nullable=False
    )
    payment_id: Mapped[str] = mapped_column(
        String, ForeignKey("payments.payment_id", ondelete="CASCADE"), nullable=False, unique=True
    )
    provider_order_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="reserved")
    restored_paise: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    reserved_until: Mapped[datetime] = mapped_column(TIMESTAMP, nullable=False)
    next_reconcile_at: Mapped[datetime | None] = mapped_column(TIMESTAMP, nullable=True)
    reconcile_lock_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reconcile_locked_at: Mapped[datetime | None] = mapped_column(TIMESTAMP, nullable=True)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, nullable=False, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        CheckConstraint("amount_paise > 0", name="ck_gym_referral_reservation_amount_positive"),
        CheckConstraint(
            "status IN ('reserved', 'spent', 'released')", name="ck_gym_referral_reservation_status"
        ),
        CheckConstraint(
            "restored_paise >= 0 AND restored_paise <= amount_paise",
            name="ck_gym_referral_reservation_restored",
        ),
        Index(
            "ix_gym_referral_reservations_reconcile",
            "status",
            "reserved_until",
            "next_reconcile_at",
        ),
    )


class GymReferralCreditLedger(Base, DemoDataMixin):
    __tablename__ = "gym_referral_credit_ledger"

    ledger_id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(
        String, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False
    )
    gym_id: Mapped[str] = mapped_column(
        String, ForeignKey("gyms.gym_id", ondelete="CASCADE"), nullable=False
    )
    attribution_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("gym_referral_attributions.attribution_id", ondelete="SET NULL"), nullable=True
    )
    payment_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("payments.payment_id", ondelete="SET NULL"), nullable=True
    )
    entry_type: Mapped[str] = mapped_column(String(24), nullable=False)
    amount_delta_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    expires_at: Mapped[datetime | None] = mapped_column(TIMESTAMP, nullable=True)
    expiry_processed_at: Mapped[datetime | None] = mapped_column(TIMESTAMP, nullable=True)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP, nullable=False, server_default=func.now())

    __table_args__ = (
        CheckConstraint(
            "entry_type IN ('earned', 'spent', 'earned_reversed', 'spent_restored', 'late_debit', 'expired')",
            name="ck_gym_referral_ledger_type",
        ),
        CheckConstraint("amount_delta_paise != 0", name="ck_gym_referral_ledger_nonzero"),
        Index("ix_gym_referral_ledger_balance", "user_id", "gym_id"),
    )


class PaymentRefund(Base):
    __tablename__ = "payment_refunds"

    refund_id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    provider_refund_id: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    payment_id: Mapped[str] = mapped_column(
        String, ForeignKey("payments.payment_id", ondelete="CASCADE"), nullable=False
    )
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    provider_event_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    processed_at: Mapped[datetime | None] = mapped_column(TIMESTAMP, nullable=True)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, nullable=False, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        CheckConstraint("amount_paise > 0", name="ck_payment_refund_amount_positive"),
        CheckConstraint("currency = 'INR'", name="ck_payment_refund_currency_inr"),
        CheckConstraint(
            "status IN ('created', 'processed', 'failed', 'review')",
            name="ck_payment_refund_status",
        ),
        Index("ix_payment_refunds_payment_status", "payment_id", "status"),
    )
