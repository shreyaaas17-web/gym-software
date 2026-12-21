"""Member area endpoints: summary, subscription status, check-in history, gym updates.

Favourites already exist at GET /users/{id}/favorites and are reused as-is.
"""
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.announcements import Announcement, AnnouncementRead
from app.models.checkins import Checkin
from app.models.financials import Payment, Subscription
from app.models.gyms import Gym
from app.models.relationships import UserFavoriteGym
from app.models.users import User
from app.core.time import utc_now

router = APIRouter(tags=["Member Area"])


def _subscription_payload(db: Session, user: User) -> dict:
    sub = (
        db.query(Subscription)
        .filter(Subscription.user_id == user.user_id)
        .order_by(Subscription.created_at.desc())
        .first()
    )
    payments = (
        db.query(Payment)
        .filter(Payment.user_id == user.user_id, Payment.payment_type == "subscription")
        .order_by(Payment.created_at.desc())
        .limit(10)
        .all()
    )
    pay_out = [
        {
            "payment_id": p.payment_id,
            "provider": p.provider,
            "amount": float(p.amount),
            "status": p.status,
            "created_at": p.created_at,
            "succeeded_at": p.succeeded_at,
        }
        for p in payments
    ]
    if not sub:
        return {"has_subscription": False, "payments": pay_out}

    tier = sub.tier
    resume_url = None
    if sub.status == "pending":
        pending = next((p for p in payments if p.status == "pending" and p.subscription_id == sub.subscription_id), None)
        if pending:
            resume_url = ((pending.payment_metadata or {}).get("init") or {}).get("authorization_url")
    period_end = sub.current_period_end
    return {
        "has_subscription": True,
        "subscription_id": sub.subscription_id,
        "status": sub.status,
        "plan_name": sub.plan_name,
        "tier_id": sub.tier_id,
        "provider": sub.provider,
        "price_monthly": float(tier.price_monthly) if tier else None,
        "features": (tier.features if tier else []) or [],
        "current_period_start": sub.current_period_start,
        "current_period_end": period_end,
        "days_left": max(0, (period_end - utc_now()).days) if period_end and sub.status == "active" else None,
        "cancel_at_period_end": bool(sub.cancel_at_period_end),
        "pending_payment_url": resume_url,
        "payments": pay_out,
    }


@router.get("/subscription")
def my_subscription(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _subscription_payload(db, user)


@router.get("/summary")
def my_summary(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    now = utc_now()
    confirmed = db.query(Checkin).filter(Checkin.user_id == user.user_id, Checkin.status == "confirmed")
    total = confirmed.count()
    last30 = confirmed.filter(Checkin.created_at >= now - timedelta(days=30)).count()

    recent = confirmed.filter(Checkin.created_at >= now - timedelta(days=200)).all()
    visit_days = {c.created_at.date() for c in recent}
    cursor = now.date() if now.date() in visit_days else now.date() - timedelta(days=1)
    streak = 0
    while cursor in visit_days:
        streak += 1
        cursor -= timedelta(days=1)

    favorites = db.query(UserFavoriteGym).filter(UserFavoriteGym.user_id == user.user_id).count()
    sub = _subscription_payload(db, user)
    return {
        "checkins_total": total,
        "checkins_30d": last30,
        "streak_days": streak,
        "favorites": favorites,
        "subscription": {
            "status": sub.get("status") if sub["has_subscription"] else None,
            "plan_name": sub.get("plan_name"),
            "days_left": sub.get("days_left"),
        },
    }


@router.get("/checkins")
def my_checkins(limit: int = 100, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = (
        db.query(Checkin, Gym.name)
        .outerjoin(Gym, Gym.gym_id == Checkin.gym_id)
        .filter(Checkin.user_id == user.user_id)
        .order_by(Checkin.created_at.desc())
        .limit(max(1, min(limit, 300)))
        .all()
    )
    return [
        {
            "checkin_id": c.checkin_id,
            "gym_id": c.gym_id,
            "gym_name": name,
            "status": c.status,
            "created_at": c.created_at,
            "confirmed_at": c.confirmed_at,
        }
        for c, name in rows
    ]


@router.get("/updates")
def gym_updates(limit: int = 30, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Published announcements from the gyms I have favourited."""
    now = utc_now()
    fav_ids = [g for (g,) in db.query(UserFavoriteGym.gym_id).filter(UserFavoriteGym.user_id == user.user_id).all()]
    if not fav_ids:
        return []
    rows = (
        db.query(Announcement, Gym.name, AnnouncementRead.read_id)
        .join(Gym, Gym.gym_id == Announcement.gym_id)
        .outerjoin(
            AnnouncementRead,
            and_(
                AnnouncementRead.announcement_id == Announcement.announcement_id,
                AnnouncementRead.user_id == user.user_id,
            ),
        )
        .filter(
            Announcement.gym_id.in_(fav_ids),
            Announcement.status == "published",
            Announcement.audience != "staff",
            or_(Announcement.expires_at.is_(None), Announcement.expires_at > now),
            or_(Announcement.publish_at.is_(None), Announcement.publish_at <= now),
        )
        .order_by(Announcement.created_at.desc())
        .limit(max(1, min(limit, 100)))
        .all()
    )
    return [
        {
            "announcement_id": a.announcement_id,
            "gym_id": a.gym_id,
            "gym_name": gym_name,
            "title": a.title,
            "content": a.content,
            "is_important": bool(a.is_important),
            "created_at": a.created_at,
            "is_read": read_id is not None,
        }
        for a, gym_name, read_id in rows
    ]
