"""Member profile and onboarding endpoints.

GET /member/profile   profile plus what is still missing for onboarding
PUT /member/profile   save the fields that are sent (others are left as they are)
"""
import re
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.time import utc_now
from app.models.member_profiles import MemberProfile
from app.models.users import User

router = APIRouter(tags=["Member Profile"])

PHONE_RE = re.compile(r"[+0-9][0-9 ()\-]{6,24}")
REQUIRED_FIELDS = ("phone", "emergency_contact_name", "emergency_contact_phone")


class MemberProfileIn(BaseModel):
    phone: Optional[str] = Field(None, max_length=32)
    date_of_birth: Optional[date] = None
    emergency_contact_name: Optional[str] = Field(None, min_length=2, max_length=120)
    emergency_contact_phone: Optional[str] = Field(None, max_length=32)
    accept_terms: Optional[bool] = None

    @field_validator("phone", "emergency_contact_phone")
    @classmethod
    def _check_phone(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        value = value.strip()
        if not PHONE_RE.fullmatch(value):
            raise ValueError("Enter a valid phone number")
        return value

    @field_validator("emergency_contact_name")
    @classmethod
    def _strip_name(cls, value: Optional[str]) -> Optional[str]:
        return value.strip() if value else value

    @field_validator("date_of_birth")
    @classmethod
    def _check_dob(cls, value: Optional[date]) -> Optional[date]:
        if value is not None and not (date(1900, 1, 1) <= value <= utc_now().date()):
            raise ValueError("Enter a valid date of birth")
        return value


def _require_member(user: User = Depends(get_current_user)) -> User:
    if str(getattr(user.role, "value", user.role)) != "gym_user":
        raise HTTPException(status_code=403, detail="Member profile is available to members only")
    return user


def _onboarding(profile: Optional[MemberProfile]) -> dict:
    missing = [f for f in REQUIRED_FIELDS if not (profile and getattr(profile, f))]
    if not (profile and profile.terms_accepted_at):
        missing.append("terms")
    return {"complete": not missing, "missing": missing}


def _payload(profile: Optional[MemberProfile]) -> dict:
    return {
        "profile": None
        if profile is None
        else {
            "phone": profile.phone,
            "date_of_birth": profile.date_of_birth,
            "emergency_contact_name": profile.emergency_contact_name,
            "emergency_contact_phone": profile.emergency_contact_phone,
            "terms_accepted_at": profile.terms_accepted_at,
            "onboarding_completed_at": profile.onboarding_completed_at,
            "updated_at": profile.updated_at,
        },
        "onboarding": _onboarding(profile),
    }


@router.get("")
def get_member_profile(db: Session = Depends(get_db), user: User = Depends(_require_member)):
    return _payload(db.get(MemberProfile, user.user_id))


@router.put("")
def save_member_profile(
    payload: MemberProfileIn,
    db: Session = Depends(get_db),
    user: User = Depends(_require_member),
):
    values = payload.model_dump(exclude_unset=True)
    accept_terms = values.pop("accept_terms", None)

    profile = db.get(MemberProfile, user.user_id)
    if profile is None:
        profile = MemberProfile(user_id=user.user_id)
        db.add(profile)
    for key, value in values.items():
        setattr(profile, key, value)

    if accept_terms and not profile.terms_accepted_at:
        profile.terms_accepted_at = utc_now()
    if _onboarding(profile)["complete"]:
        profile.onboarding_completed_at = profile.onboarding_completed_at or utc_now()
    else:
        profile.onboarding_completed_at = None

    db.commit()
    db.refresh(profile)
    return _payload(profile)
