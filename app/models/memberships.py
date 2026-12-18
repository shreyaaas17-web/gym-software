"""Gym plans, memberships and gym-registration approvals (college-project flow).

New tables only - nothing existing is altered. They are created on startup
by app/main.py (Base.metadata.create_all for these tables).
"""
from uuid import uuid4

from sqlalchemy import (
    DECIMAL, JSON, TIMESTAMP, Boolean, Column, ForeignKey, Integer, String, Text, func,
)

from app.core.database import Base


class GymPlan(Base):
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


class GymMembership(Base):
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
    starts_at = Column(TIMESTAMP, nullable=False)
    ends_at = Column(TIMESTAMP, nullable=False)
    created_at = Column(TIMESTAMP, server_default=func.now(), nullable=False)


class GymApproval(Base):
    """Admin decision on a newly registered gym."""
    __tablename__ = "gym_approvals"

    approval_id = Column(String, primary_key=True, default=lambda: str(uuid4()))
    gym_id = Column(String, ForeignKey("gyms.gym_id", ondelete="CASCADE"), nullable=False, index=True)
    decision = Column(String, nullable=False)  # approved | rejected | resubmitted
    reason = Column(Text, nullable=True)
    decided_by = Column(String, nullable=True)
    decided_at = Column(TIMESTAMP, server_default=func.now(), nullable=False)
