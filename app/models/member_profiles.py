from sqlalchemy import Column, Date, ForeignKey, String, func

from app.core.database import Base
from app.models.types import TIMESTAMP


class MemberProfile(Base):
    """Contact and onboarding details for a gym member (one row per member)."""

    __tablename__ = "member_profiles"

    user_id = Column(
        String,
        ForeignKey("users.user_id", ondelete="CASCADE"),
        primary_key=True,
    )
    phone = Column(String(32), nullable=True)
    date_of_birth = Column(Date, nullable=True)
    emergency_contact_name = Column(String(120), nullable=True)
    emergency_contact_phone = Column(String(32), nullable=True)
    terms_accepted_at = Column(TIMESTAMP, nullable=True)
    onboarding_completed_at = Column(TIMESTAMP, nullable=True)
    created_at = Column(TIMESTAMP, nullable=False, server_default=func.now())
    updated_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
