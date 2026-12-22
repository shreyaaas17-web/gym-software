"""Gym owner dashboard endpoints.

Everything here is scoped to the signed-in gym owner's own gyms.
Existing endpoints (create/update gym, QR codes, publish announcements,
verification upload) are reused by the dashboard; this router only adds what
was missing: listing *my* gyms in any status, stats, and draft-aware
announcement listing.
"""
from collections import Counter
from datetime import datetime, timedelta
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.announcements import Announcement
from app.models.checkins import Checkin
from app.models.financials import GymPayoutRequest
from app.models.gyms import Gym
from app.models.leads import GymLead
from app.models.relationships import GymStaff, UserFavoriteGym
from app.models.users import User
from app.models.verifications import VerificationApplication
from app.schemas.gyms import GymResponse
from app.schemas.payouts import GymPayoutRequestCreate, GymPayoutRequestOut
from app.schemas.leads import (
    GymLeadCreate,
    GymLeadListResponse,
    GymLeadResponse,
    GymLeadUpdate,
    LeadStatus,
)
from app.core.time import utc_now

router = APIRouter(tags=["Owner Dashboard"])


def owner_required(user: User = Depends(get_current_user)) -> User:
    if user.role != "gym_owner":
        raise HTTPException(status_code=403, detail="Gym owner access required")
    return user


def _owned_gym(db: Session, gym_id: str, owner: User) -> Gym:
    gym = db.query(Gym).filter(Gym.gym_id == gym_id).first()
    if not gym:
        raise HTTPException(status_code=404, detail="Gym not found")
    if gym.owner_id != owner.user_id:
        raise HTTPException(status_code=403, detail="Not authorized for this gym")
    return gym


@router.get("/gyms", response_model=List[GymResponse])
def my_gyms(db: Session = Depends(get_db), owner: User = Depends(owner_required)):
    """All gyms I own, including drafts and suspended ones (the public list hides those)."""
    return (
        db.query(Gym)
        .filter(Gym.owner_id == owner.user_id)
        .order_by(Gym.created_at.desc())
        .all()
    )


def _gym_profile_completeness(gym: Gym) -> dict:
    checks = {
        "name": bool(gym.name and gym.name.strip()),
        "address": bool(gym.address and gym.address.strip()),
        "contact": bool(
            (gym.contact_phone and gym.contact_phone.strip())
            or (gym.contact_email and gym.contact_email.strip())
        ),
        "description": bool(gym.description and gym.description.strip()),
        "capacity": gym.capacity is not None and gym.capacity > 0,
        "equipment": bool(
            isinstance(gym.equipment, list)
            and any(isinstance(item, str) and item.strip() for item in gym.equipment)
        ),
        "facilities": bool(
            isinstance(gym.facilities, list)
            and any(isinstance(item, str) and item.strip() for item in gym.facilities)
        ),
    }
    missing = [field for field, complete in checks.items() if not complete]
    completed = len(checks) - len(missing)
    return {
        "gym_id": gym.gym_id,
        "complete": not missing,
        "completed": completed,
        "total": len(checks),
        "percentage": round(completed / len(checks) * 100),
        "missing": missing,
    }


@router.get("/gyms/profile-completeness")
def my_gym_profile_completeness(
    db: Session = Depends(get_db),
    owner: User = Depends(owner_required),
):
    gyms = (
        db.query(Gym)
        .filter(Gym.owner_id == owner.user_id)
        .order_by(Gym.created_at.desc())
        .all()
    )
    return [_gym_profile_completeness(gym) for gym in gyms]


@router.get("/gyms/{gym_id}/leads", response_model=GymLeadListResponse)
def list_gym_leads(
    gym_id: str,
    status: LeadStatus | None = None,
    q: str | None = None,
    skip: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
    owner: User = Depends(owner_required),
):
    _owned_gym(db, gym_id, owner)
    limit = max(1, min(limit, 100))
    skip = max(0, skip)
    query = db.query(GymLead).filter(GymLead.gym_id == gym_id)
    if status:
        query = query.filter(GymLead.status == status)
    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(
            or_(
                GymLead.full_name.ilike(term),
                GymLead.email.ilike(term),
                GymLead.phone.ilike(term),
            )
        )
    total = query.count()
    leads = (
        query.order_by(GymLead.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return {"leads": leads, "total": total}


@router.post("/gyms/{gym_id}/leads", response_model=GymLeadResponse, status_code=201)
def create_manual_gym_lead(
    gym_id: str,
    payload: GymLeadCreate,
    db: Session = Depends(get_db),
    owner: User = Depends(owner_required),
):
    _owned_gym(db, gym_id, owner)
    lead = GymLead(
        gym_id=gym_id,
        created_by=owner.user_id,
        full_name=payload.full_name,
        email=str(payload.email) if payload.email else None,
        phone=payload.phone,
        message=payload.message,
        source="owner_manual",
    )
    db.add(lead)
    db.commit()
    db.refresh(lead)
    return lead


@router.patch(
    "/gyms/{gym_id}/leads/{lead_id}",
    response_model=GymLeadResponse,
)
def update_gym_lead(
    gym_id: str,
    lead_id: str,
    payload: GymLeadUpdate,
    db: Session = Depends(get_db),
    owner: User = Depends(owner_required),
):
    _owned_gym(db, gym_id, owner)
    lead = (
        db.query(GymLead)
        .filter(GymLead.lead_id == lead_id, GymLead.gym_id == gym_id)
        .first()
    )
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="Provide a status or notes update")
    for field, value in updates.items():
        setattr(lead, field, value)
    db.commit()
    db.refresh(lead)
    return lead


@router.get("/verification")
def my_verification(db: Session = Depends(get_db), owner: User = Depends(owner_required)):
    """Is the owner verified, and what is the state of the latest application?"""
    apps = (
        db.query(VerificationApplication)
        .filter(
            VerificationApplication.applicant_type == "gym_owner",
            VerificationApplication.applicant_id == owner.user_id,
        )
        .order_by(VerificationApplication.submitted_at.desc())
        .all()
    )
    latest = apps[0] if apps else None
    return {
        "verified": any(a.status == "approved" for a in apps),
        "latest": None if not latest else {
            "application_id": latest.application_id,
            "status": latest.status,
            "submitted_at": latest.submitted_at,
            "rejection_reason": latest.rejection_reason,
            "info_request": getattr(latest, "info_request", None),
        },
    }


@router.get("/gyms/{gym_id}/overview")
def gym_overview(gym_id: str, db: Session = Depends(get_db), owner: User = Depends(owner_required)):
    gym = _owned_gym(db, gym_id, owner)
    now = utc_now()

    confirmed = db.query(Checkin).filter(Checkin.gym_id == gym_id, Checkin.status == "confirmed")
    total = confirmed.count()
    last7 = confirmed.filter(Checkin.created_at >= now - timedelta(days=7)).count()
    last30 = confirmed.filter(Checkin.created_at >= now - timedelta(days=30)).count()
    unique30 = (
        db.query(func.count(func.distinct(Checkin.user_id)))
        .filter(
            Checkin.gym_id == gym_id,
            Checkin.status == "confirmed",
            Checkin.created_at >= now - timedelta(days=30),
        )
        .scalar()
        or 0
    )

    start = (now - timedelta(days=13)).replace(hour=0, minute=0, second=0, microsecond=0)
    rows = (
        db.query(Checkin.created_at)
        .filter(Checkin.gym_id == gym_id, Checkin.status == "confirmed", Checkin.created_at >= start)
        .all()
    )
    per_day = Counter(r[0].date() for r in rows)
    daily = []
    for i in range(14):
        d = start.date() + timedelta(days=i)
        daily.append({"date": d.isoformat(), "count": per_day.get(d, 0)})

    favorites = db.query(func.count(UserFavoriteGym.favorite_id)).filter(UserFavoriteGym.gym_id == gym_id).scalar() or 0
    staff = db.query(func.count(GymStaff.staff_id)).filter(GymStaff.gym_id == gym_id).scalar() or 0
    ann = dict(
        db.query(Announcement.status, func.count(Announcement.announcement_id))
        .filter(Announcement.gym_id == gym_id)
        .group_by(Announcement.status)
        .all()
    )

    return {
        "gym_id": gym.gym_id,
        "name": gym.name,
        "status": gym.status,
        "average_rating": float(gym.average_rating or 0),
        "total_ratings": gym.total_ratings or 0,
        "checkins_total": total,
        "checkins_7d": last7,
        "checkins_30d": last30,
        "unique_members_30d": unique30,
        "favorites": favorites,
        "staff": staff,
        "announcements": {str(k): v for k, v in ann.items()},
        "daily_checkins": daily,
    }


@router.get("/gyms/{gym_id}/recent-checkins")
def recent_checkins(gym_id: str, limit: int = 20, db: Session = Depends(get_db),
                    owner: User = Depends(owner_required)):
    _owned_gym(db, gym_id, owner)
    rows = (
        db.query(Checkin, User.full_name)
        .join(User, User.user_id == Checkin.user_id)
        .filter(Checkin.gym_id == gym_id)
        .order_by(Checkin.created_at.desc())
        .limit(max(1, min(limit, 100)))
        .all()
    )
    return [
        {
            "checkin_id": c.checkin_id,
            "member_name": name,
            "status": c.status,
            "created_at": c.created_at,
        }
        for c, name in rows
    ]


@router.get("/gyms/{gym_id}/announcements")
def all_announcements(gym_id: str, db: Session = Depends(get_db), owner: User = Depends(owner_required)):
    """Drafts, published and archived announcements (the member-facing list only shows published)."""
    _owned_gym(db, gym_id, owner)
    rows = (
        db.query(Announcement)
        .filter(Announcement.gym_id == gym_id)
        .order_by(Announcement.created_at.desc())
        .limit(100)
        .all()
    )
    return [
        {
            "announcement_id": a.announcement_id,
            "title": a.title,
            "content": a.content,
            "audience": a.audience,
            "status": a.status,
            "is_important": bool(a.is_important),
            "created_at": a.created_at,
            "publish_at": a.publish_at,
            "expires_at": a.expires_at,
        }
        for a in rows
    ]


@router.post("/gyms/{gym_id}/announcements/{announcement_id}/archive")
def archive_announcement(gym_id: str, announcement_id: str, db: Session = Depends(get_db),
                         owner: User = Depends(owner_required)):
    _owned_gym(db, gym_id, owner)
    a = (
        db.query(Announcement)
        .filter(Announcement.announcement_id == announcement_id, Announcement.gym_id == gym_id)
        .first()
    )
    if not a:
        raise HTTPException(status_code=404, detail="Announcement not found")
    a.status = "archived"
    db.add(a)
    db.commit()
    return {"announcement_id": a.announcement_id, "status": a.status}


@router.get(
    "/gyms/{gym_id}/payout-requests",
    response_model=list[GymPayoutRequestOut],
)
def list_gym_payout_requests(
    gym_id: str,
    db: Session = Depends(get_db),
    owner: User = Depends(owner_required),
):
    _owned_gym(db, gym_id, owner)
    return (
        db.query(GymPayoutRequest)
        .filter(GymPayoutRequest.gym_id == gym_id)
        .order_by(GymPayoutRequest.created_at.desc())
        .limit(100)
        .all()
    )


@router.post(
    "/gyms/{gym_id}/payout-requests",
    response_model=GymPayoutRequestOut,
    status_code=201,
)
def create_gym_payout_request(
    gym_id: str,
    payload: GymPayoutRequestCreate,
    db: Session = Depends(get_db),
    owner: User = Depends(owner_required),
):
    gym = _owned_gym(db, gym_id, owner)
    payout_request = GymPayoutRequest(
        gym_id=gym_id,
        requested_by=owner.user_id,
        amount=payload.amount,
        currency=str(gym.payout_currency or "GHS").upper(),
        note=payload.note,
        status="pending",
    )
    db.add(payout_request)
    db.commit()
    db.refresh(payout_request)
    return payout_request
