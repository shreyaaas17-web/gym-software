from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator


LeadStatus = Literal["new", "contacted", "trial", "converted", "lost"]


class GymLeadCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=32)
    message: str | None = Field(default=None, max_length=2000)

    @field_validator("full_name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Name must contain at least 2 characters")
        return value

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("message")
    @classmethod
    def normalize_message(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @model_validator(mode="after")
    def require_contact_method(self):
        if not self.email and not self.phone:
            raise ValueError("Provide an email address or phone number")
        return self


class GymLeadUpdate(BaseModel):
    status: LeadStatus | None = None
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("status")
    @classmethod
    def reject_null_status(cls, value: LeadStatus | None) -> LeadStatus | None:
        if value is None:
            raise ValueError("Status cannot be null")
        return value

    @field_validator("notes")
    @classmethod
    def normalize_notes(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class GymLeadResponse(BaseModel):
    lead_id: str
    gym_id: str
    full_name: str
    email: EmailStr | None
    phone: str | None
    message: str | None
    notes: str | None
    status: LeadStatus
    source: Literal["public_form", "owner_manual"]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class GymLeadListResponse(BaseModel):
    leads: list[GymLeadResponse]
    total: int
