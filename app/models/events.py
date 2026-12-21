from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import uuid4

from sqlalchemy import (
    DECIMAL,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.model_mixins import DemoDataMixin
from app.models.types import TIMESTAMP

if TYPE_CHECKING:
    from app.models.financials import Payment


class GymEvent(Base, DemoDataMixin):
    __tablename__ = "gym_events"
    __table_args__ = (
        CheckConstraint("ticket_capacity > 0", name="ck_gym_events_capacity_positive"),
        CheckConstraint(
            "tickets_claimed >= 0 AND tickets_claimed <= ticket_capacity",
            name="ck_gym_events_claimed_capacity",
        ),
        CheckConstraint("ticket_price >= 0", name="ck_gym_events_price_nonnegative"),
        CheckConstraint(
            "status IN ('published', 'cancelled')",
            name="ck_gym_events_status",
        ),
        Index("ix_gym_events_status_starts_at", "status", "starts_at"),
    )

    event_id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    gym_id: Mapped[str] = mapped_column(
        String, ForeignKey("gyms.gym_id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    starts_at: Mapped[datetime] = mapped_column(TIMESTAMP, nullable=False)
    ticket_capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    tickets_claimed: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    ticket_price: Mapped[Decimal] = mapped_column(
        DECIMAL(12, 2), nullable=False, default=0, server_default="0"
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="published", server_default="published"
    )
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, nullable=False, server_default=func.now(), onupdate=func.now()
    )


class GymEventRegistration(Base, DemoDataMixin):
    __tablename__ = "gym_event_registrations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('reserved', 'confirmed', 'expired')",
            name="ck_gym_event_registrations_status",
        ),
        UniqueConstraint("event_id", "user_id", name="uq_gym_event_registration_member"),
        UniqueConstraint("payment_id", name="uq_gym_event_registration_payment"),
        Index("ix_gym_event_registrations_event_status", "event_id", "status"),
    )

    registration_id: Mapped[str] = mapped_column(
        String, primary_key=True, default=lambda: str(uuid4())
    )
    event_id: Mapped[str] = mapped_column(
        String, ForeignKey("gym_events.event_id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False
    )
    payment_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("payments.payment_id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="reserved", server_default="reserved"
    )
    checked_in_at: Mapped[datetime | None] = mapped_column(TIMESTAMP, nullable=True)
    checked_in_by: Mapped[str | None] = mapped_column(
        String, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True
    )
    reserved_until: Mapped[datetime | None] = mapped_column(TIMESTAMP, nullable=True)
    next_reconcile_at: Mapped[datetime | None] = mapped_column(TIMESTAMP, nullable=True)
    reconcile_lock_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reconcile_locked_at: Mapped[datetime | None] = mapped_column(TIMESTAMP, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, nullable=False, server_default=func.now()
    )

    payment: Mapped[Payment | None] = relationship("Payment")
