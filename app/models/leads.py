from uuid import uuid4

from sqlalchemy import (
    CheckConstraint,
    Column,
    ForeignKey,
    Index,
    String,
    TIMESTAMP,
    Text,
    func,
)

from app.core.database import Base
from app.models.types import TIMESTAMP


class GymLead(Base):
    __tablename__ = "gym_leads"
    __table_args__ = (
        CheckConstraint(
            "status IN ('new', 'contacted', 'trial', 'converted', 'lost')",
            name="ck_gym_leads_status",
        ),
        CheckConstraint(
            "source IN ('public_form', 'owner_manual')",
            name="ck_gym_leads_source",
        ),
        Index("ix_gym_leads_gym_status_created", "gym_id", "status", "created_at"),
    )

    lead_id = Column(String, primary_key=True, default=lambda: str(uuid4()))
    gym_id = Column(
        String,
        ForeignKey("gyms.gym_id", ondelete="CASCADE"),
        nullable=False,
    )
    created_by = Column(
        String,
        ForeignKey("users.user_id", ondelete="SET NULL"),
        nullable=True,
    )
    full_name = Column(String(120), nullable=False)
    email = Column(String(254), nullable=True)
    phone = Column(String(32), nullable=True)
    message = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)
    status = Column(String(16), nullable=False, server_default="new")
    source = Column(String(24), nullable=False)
    created_at = Column(TIMESTAMP, nullable=False, server_default=func.now())
    updated_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
