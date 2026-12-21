from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


SupportCategory = Literal[
    "account", "membership", "payment", "gym", "event", "technical", "other"
]
SupportStatus = Literal["open", "in_progress", "resolved", "closed"]


class SupportRequestCreate(BaseModel):
    subject: str = Field(min_length=5, max_length=160)
    category: SupportCategory
    message: str = Field(min_length=10, max_length=4000)

    @field_validator("subject", "message", mode="before")
    @classmethod
    def strip_nonblank_text(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        normalized = value.strip()
        if not normalized:
            raise ValueError("Text cannot be blank")
        return normalized


class SupportRequestUpdate(BaseModel):
    status: SupportStatus | None = None
    admin_response: str | None = Field(default=None, max_length=4000)


class SupportRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    request_id: str
    user_id: str
    subject: str
    category: str
    message: str
    status: str
    admin_response: str | None
    assigned_to: str | None
    resolved_at: datetime | None
    created_at: datetime
    updated_at: datetime
