"""Gym-specific plans, memberships, and registration decisions."""
from uuid import uuid4
from datetime import datetime

from sqlalchemy import (
    DECIMAL,
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import relationship
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.types import TIMESTAMP
from app.core.model_mixins import DemoDataMixin


class GymPlan(Base, DemoDataMixin):
    """A membership plan that one gym sells (price per month, duration in days)."""
    __tablename__ = "gym_plans"

    plan_id = Column(String, primary_key=True, default=lambda: str(uuid4()))
    gym_id = Column(String, ForeignKey("gyms.gym_id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String, nullable=False)
    price_monthly = Column(DECIMAL(12, 2), nullable=False)
    duration_days = Column(Integer, nullable=False, default=30)
    features = Column(JSON, default=list)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(TIMESTAMP, server_default=func.now(), nullable=False)
    updated_at = Column(TIMESTAMP, server_default=func.now(), onupdate=func.now(), nullable=False)
    deleted_at = Column(TIMESTAMP, nullable=True)

    __table_args__ = (
        CheckConstraint("price_monthly >= 0", name="ck_gym_plans_price_nonnegative"),
        CheckConstraint("duration_days > 0", name="ck_gym_plans_duration_positive"),
    )


class GymMembership(Base, DemoDataMixin):
    """A user who joined a gym with a plan."""
    __tablename__ = "gym_memberships"

    membership_id = Column(String, primary_key=True, default=lambda: str(uuid4()))
    user_id = Column(String, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    gym_id = Column(String, ForeignKey("gyms.gym_id", ondelete="CASCADE"), nullable=False, index=True)
    plan_id = Column(String, ForeignKey("gym_plans.plan_id", ondelete="SET NULL"), nullable=True)
    plan_name = Column(String, nullable=False)
    amount_paid = Column(DECIMAL(12, 2), nullable=False, default=0)
    payment_method = Column(String, nullable=True)
    payment_id = Column(String, nullable=True)
    status = Column(String, nullable=False, default="active")  # active | cancelled
    cancelled_at: Mapped[datetime | None] = mapped_column(TIMESTAMP, nullable=True)
    starts_at = Column(TIMESTAMP, nullable=False)
    ends_at = Column(TIMESTAMP, nullable=False)
    created_at = Column(TIMESTAMP, server_default=func.now(), nullable=False)
    updated_at = Column(TIMESTAMP, server_default=func.now(), onupdate=func.now(), nullable=False)
    deleted_at = Column(TIMESTAMP, nullable=True)

    __table_args__ = (
        CheckConstraint("amount_paid >= 0", name="ck_gym_memberships_amount_nonnegative"),
        CheckConstraint("ends_at > starts_at", name="ck_gym_memberships_period_valid"),
        CheckConstraint("status IN ('active', 'cancelled')", name="ck_gym_memberships_status"),
    )


class GymApproval(Base, DemoDataMixin):
    """Admin decision on a newly registered gym."""
    __tablename__ = "gym_approvals"

    approval_id = Column(String, primary_key=True, default=lambda: str(uuid4()))
    gym_id = Column(String, ForeignKey("gyms.gym_id", ondelete="CASCADE"), nullable=False, index=True)
    decision = Column(String, nullable=False)  # approved | rejected | resubmitted
    reason = Column(Text, nullable=True)
    decided_by = Column(String, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True)
    decided_at = Column(TIMESTAMP, server_default=func.now(), nullable=False)
    created_at = Column(TIMESTAMP, server_default=func.now(), nullable=False)
    updated_at = Column(TIMESTAMP, server_default=func.now(), onupdate=func.now(), nullable=False)
    deleted_at = Column(TIMESTAMP, nullable=True)

    gym = relationship("Gym")
    decider = relationship("User", foreign_keys=[decided_by])

    __table_args__ = (
        CheckConstraint("decision IN ('approved', 'rejected', 'resubmitted')", name="ck_gym_approvals_decision"),
    )
