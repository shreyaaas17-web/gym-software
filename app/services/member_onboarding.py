from typing import TypedDict

from app.models.member_profiles import MemberProfile

REQUIRED_FIELDS = ("phone", "emergency_contact_name", "emergency_contact_phone")


class MemberOnboardingStatus(TypedDict):
    complete: bool
    missing: list[str]


def member_onboarding_status(profile: MemberProfile | None) -> MemberOnboardingStatus:
    missing = [
        field
        for field in REQUIRED_FIELDS
        if not (profile and str(getattr(profile, field) or "").strip())
    ]
    if not (profile and profile.terms_accepted_at):
        missing.append("terms")
    return {"complete": not missing, "missing": missing}
