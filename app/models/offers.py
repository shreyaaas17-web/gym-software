from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.model_mixins import DemoDataMixin
from app.models.types import TIMESTAMP


class GymCampaign(Base, DemoDataMixin):
    __tablename__ = "gym_campaigns"

    campaign_id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    gym_id: Mapped[str] = mapped_column(
        String, ForeignKey("gyms.gym_id", ondelete="CASCADE"), nullable=False
    )
    created_by: Mapped[str | None] = mapped_column(
        String, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, nullable=False, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        Index("ix_gym_campaigns_gym_active", "gym_id", "is_active"),
    )


class GymOffer(Base, DemoDataMixin):
    __tablename__ = "gym_offers"

    offer_id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    campaign_id: Mapped[str] = mapped_column(
        String, ForeignKey("gym_campaigns.campaign_id", ondelete="CASCADE"), nullable=False
    )
    gym_id: Mapped[str] = mapped_column(
        String, ForeignKey("gyms.gym_id", ondelete="CASCADE"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    discount_type: Mapped[str] = mapped_column(String(16), nullable=False)
    # Percentage discounts are stored in basis points; fixed discounts in paise.
    discount_value: Mapped[int] = mapped_column(Integer, nullable=False)
    starts_at: Mapped[datetime] = mapped_column(TIMESTAMP, nullable=False)
    ends_at: Mapped[datetime] = mapped_column(TIMESTAMP, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, nullable=False, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "discount_type IN ('percentage', 'fixed')", name="ck_gym_offers_discount_type"
        ),
        CheckConstraint("discount_value > 0", name="ck_gym_offers_discount_value_positive"),
        CheckConstraint(
            "discount_type != 'percentage' OR discount_value <= 10000",
            name="ck_gym_offers_percentage_max",
        ),
        CheckConstraint("ends_at > starts_at", name="ck_gym_offers_dates"),
        UniqueConstraint("gym_id", "code", name="uq_gym_offers_gym_code"),
        Index("ix_gym_offers_campaign_active", "campaign_id", "is_active"),
    )


class GymOfferRedemption(Base, DemoDataMixin):
    """One current or completed offer claim per member and offer."""

    __tablename__ = "gym_offer_redemptions"

    redemption_id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    offer_id: Mapped[str] = mapped_column(
        String, ForeignKey("gym_offers.offer_id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False
    )
    payment_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("payments.payment_id", ondelete="SET NULL"), nullable=True, unique=True
    )
    provider_order_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="reserved")
    base_amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    discount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    payable_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    reserved_until: Mapped[datetime | None] = mapped_column(TIMESTAMP, nullable=True)
    next_reconcile_at: Mapped[datetime | None] = mapped_column(TIMESTAMP, nullable=True)
    reconcile_lock_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reconcile_locked_at: Mapped[datetime | None] = mapped_column(TIMESTAMP, nullable=True)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, nullable=False, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('reserved', 'redeemed', 'released')", name="ck_gym_offer_redemption_status"
        ),
        CheckConstraint(
            "base_amount_paise > 0 AND discount_paise >= 0 AND payable_paise >= 100 "
            "AND base_amount_paise = discount_paise + payable_paise",
            name="ck_gym_offer_redemption_amounts",
        ),
        UniqueConstraint("offer_id", "user_id", name="uq_gym_offer_redemption_member"),
        Index("ix_gym_offer_redemptions_reconcile", "status", "reserved_until", "next_reconcile_at"),
        Index("ix_gym_offer_redemptions_provider_order", "provider_order_id"),
    )
