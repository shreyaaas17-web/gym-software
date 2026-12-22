from uuid import uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    TIMESTAMP,
    Text,
    func,
)
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.types import TIMESTAMP


class FitnessProfile(Base):
    __tablename__ = "fitness_profiles"
    __table_args__ = (
        CheckConstraint(
            "goal IN ('strength', 'hypertrophy', 'fat_loss', 'endurance', 'general')",
            name="ck_fitness_profiles_goal",
        ),
        CheckConstraint(
            "experience_level IN ('beginner', 'intermediate', 'advanced')",
            name="ck_fitness_profiles_experience",
        ),
        CheckConstraint("days_per_week BETWEEN 2 AND 6", name="ck_fitness_profiles_days"),
        CheckConstraint(
            "session_minutes BETWEEN 20 AND 120",
            name="ck_fitness_profiles_session_minutes",
        ),
        CheckConstraint("location IN ('gym', 'home')", name="ck_fitness_profiles_location"),
    )

    user_id = Column(
        String,
        ForeignKey("users.user_id", ondelete="CASCADE"),
        primary_key=True,
    )
    goal = Column(String(32), nullable=False, default="general")
    experience_level = Column(String(32), nullable=False, default="beginner")
    days_per_week = Column(Integer, nullable=False, default=3)
    session_minutes = Column(Integer, nullable=False, default=60)
    location = Column(String(16), nullable=False, default="gym")
    equipment = Column(JSON, nullable=False, default=list)
    injuries = Column(JSON, nullable=False, default=list)
    dietary_preferences = Column(JSON, nullable=False, default=list)
    allergies = Column(JSON, nullable=False, default=list)
    ai_data_sharing_consent = Column(Boolean, nullable=False, default=False, server_default="false")
    created_at = Column(TIMESTAMP, nullable=False, server_default=func.now())
    updated_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    user = relationship("User", back_populates="fitness_profile")


class AIConversation(Base):
    __tablename__ = "ai_conversations"
    __table_args__ = (
        Index("ix_ai_conversations_user_updated", "user_id", "updated_at"),
        CheckConstraint(
            "assistant IN ('lobby', 'kitchen', 'squat_rack', 'reception', "
            "'general', 'diet', 'fitness', 'enquiries')",
            name="ck_ai_conversations_assistant",
        ),
        CheckConstraint(
            "role_scope IN ('gym_user', 'gym_owner', 'admin')",
            name="ck_ai_conversations_role_scope",
        ),
    )

    conversation_id = Column(String, primary_key=True, default=lambda: str(uuid4()))
    user_id = Column(
        String,
        ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
    )
    title = Column(String(120), nullable=False, default="New conversation")
    assistant = Column(String(20), nullable=False, default="lobby", server_default="general")
    role_scope = Column(String(20), nullable=False, default="gym_user", server_default="gym_user")
    gym_id = Column(
        String,
        ForeignKey("gyms.gym_id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at = Column(TIMESTAMP, nullable=False, server_default=func.now())
    updated_at = Column(
        TIMESTAMP,
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    messages = relationship(
        "AIMessage",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="AIMessage.created_at",
    )


class AIMessage(Base):
    __tablename__ = "ai_messages"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant')", name="ck_ai_messages_role"),
        Index("ix_ai_messages_conversation_created", "conversation_id", "created_at"),
    )

    message_id = Column(String, primary_key=True, default=lambda: str(uuid4()))
    conversation_id = Column(
        String,
        ForeignKey("ai_conversations.conversation_id", ondelete="CASCADE"),
        nullable=False,
    )
    role = Column(String(12), nullable=False)
    content = Column(Text, nullable=False)
    created_at = Column(TIMESTAMP, nullable=False, server_default=func.now())

    conversation = relationship("AIConversation", back_populates="messages")


class FitnessPlan(Base):
    __tablename__ = "fitness_plans"
    __table_args__ = (
        CheckConstraint("plan_type IN ('workout', 'diet')", name="ck_fitness_plans_type"),
        Index("ix_fitness_plans_user_created", "user_id", "created_at"),
    )

    plan_id = Column(String, primary_key=True, default=lambda: str(uuid4()))
    user_id = Column(
        String,
        ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
    )
    plan_type = Column(String(20), nullable=False)
    title = Column(String(160), nullable=False)
    plan_data = Column(JSON, nullable=False)
    created_at = Column(TIMESTAMP, nullable=False, server_default=func.now())
