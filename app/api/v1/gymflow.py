"""Gym flow endpoints: gym plans, plan->gyms price search, join a gym,
owner plan/member management and admin approval of newly registered gyms.

Mounted at /api/v1/gymflow (see app/main.py).
"""
import hashlib
from decimal import Decimal
from typing import List, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, get_db
from app.crud.gym import _active_gym_owner_verified_filter
from app.models.gyms import Gym
from app.models.memberships import GymApproval, GymMembership, GymPlan
from app.models.users import User
from app.models.verifications import VerificationApplication
from app.core.time import utc_now
from app.models.financials import Payment
from app.models.member_profiles import MemberProfile
from app.services.gym_checkout import GYM_KIND, activate_gym_membership, is_gym_payment
from app.services.member_onboarding import member_onboarding_status
from app.services.razorpay_service import RazorpayService

router = APIRouter(tags=["Gym Flow"])
razorpay_service = RazorpayService()

# ----------------------------------------------------------------- helpers
DEFAULT_PLANS = [
    ("Monthly Pass", 30, 1.00, ["Full gym access", "Locker"]),
    ("Quarterly Pass", 90, 0.90, ["Full gym access", "Locker", "1 free trainer session"]),
    ("Yearly Pass", 365, 0.75, ["Full gym access", "Locker", "Monthly body analysis", "2 free trainer sessions"]),
]
PRICE_BAND = {"basic": (600, 850), "standard": (900, 1250), "premium": (1300, 1900)}


def _role(user: User) -> str:
    return str(getattr(user.role, "value", user.role))


def _months(days: int) -> int:
    return max(1, int(round((days or 30) / 30.0)))


def ensure_default_plans(db: Session, gym: Gym) -> bool:
    """Give a gym three starter plans (price depends on its tier, stable per gym)."""
    exists = db.query(GymPlan.plan_id).filter(GymPlan.gym_id == gym.gym_id).first()
    if exists:
        return False
    lo, hi = PRICE_BAND.get(str(gym.subscription_tier), (700, 1100))
    h = int(hashlib.md5(gym.gym_id.encode()).hexdigest()[:8], 16)
    base = lo + (h % (hi - lo + 1))
    for name, days, mult, feats in DEFAULT_PLANS:
        price = int(round(base * mult / 10.0)) * 10
        db.add(
            GymPlan(
                gym_id=gym.gym_id,
                name=name,
                price_monthly=price,
                duration_days=days,
                features=feats,
                is_demo=bool(gym.is_demo),
            )
        )
    return True


def _plan_out(p: GymPlan) -> dict:
    price = float(p.price_monthly)
    return {
        "plan_id": p.plan_id,
        "gym_id": p.gym_id,
        "name": p.name,
        "price_monthly": price,
        "duration_days": p.duration_days,
        "total_price": round(price * _months(p.duration_days), 2),
        "features": p.features or [],
        "is_active": bool(p.is_active),
    }


def _gym_out(g: Gym) -> dict:
    return {
        "gym_id": g.gym_id,
        "name": g.name,
        "address": g.address,
        "description": g.description,
        "subscription_tier": str(g.subscription_tier),
        "average_rating": float(g.average_rating or 0),
        "total_ratings": g.total_ratings or 0,
        "capacity": g.capacity,
        "equipment": g.equipment or [],
        "facilities": g.facilities or [],
        "latitude": float(g.latitude) if g.latitude is not None else None,
        "longitude": float(g.longitude) if g.longitude is not None else None,
        "status": str(g.status),
    }


def _membership_out(m: GymMembership, gym_name: Optional[str] = None) -> dict:
    now = utc_now()
    expired = m.ends_at <= now
    status = "cancelled" if m.status == "cancelled" else ("expired" if expired else "active")
    return {
        "membership_id": m.membership_id,
        "gym_id": m.gym_id,
        "gym_name": gym_name,
        "plan_name": m.plan_name,
        "amount_paid": float(m.amount_paid or 0),
        "payment_method": m.payment_method,
        "status": status,
        "starts_at": m.starts_at,
        "ends_at": m.ends_at,
        "days_left": max(0, (m.ends_at - now).days) if status == "active" else 0,
        "created_at": m.created_at,
    }


def admin_required(user: User = Depends(get_current_user)) -> User:
    if _role(user) not in {"admin", "superadmin"}:
        raise HTTPException(status_code=403, detail="Admin access required")
    return user


def owner_required(user: User = Depends(get_current_user)) -> User:
    if _role(user) != "gym_owner":
        raise HTTPException(status_code=403, detail="Gym owner access required")
    return user


def _owned_gym(db: Session, gym_id: str, owner: User) -> Gym:
    gym = db.query(Gym).filter(Gym.gym_id == gym_id).first()
    if not gym:
        raise HTTPException(status_code=404, detail="Gym not found")
    if gym.owner_id != owner.user_id:
        raise HTTPException(status_code=403, detail="Not your gym")
    return gym


# --------------------------------------------------------- public: plans
@router.get("/plans/search")
def search_gyms_by_price(
    max_price: float = Query(..., gt=0, description="Monthly budget in rupees"),
    q: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """Gyms that sell at least one plan costing <= max_price per month."""
    query = db.query(Gym).filter(Gym.status == "active", _active_gym_owner_verified_filter(db))
    if q and q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(Gym.name.ilike(like) | Gym.address.ilike(like))
    gyms = query.order_by(Gym.name).all()

    created = False
    for g in gyms:
        created = ensure_default_plans(db, g) or created
    if created:
        db.commit()

    ids = [g.gym_id for g in gyms]
    plans = []
    if ids:
        plans = (
            db.query(GymPlan)
            .filter(GymPlan.gym_id.in_(ids), GymPlan.is_active.is_(True), GymPlan.price_monthly <= max_price)
            .order_by(GymPlan.price_monthly)
            .all()
        )
    by_gym: dict = {}
    for p in plans:
        by_gym.setdefault(p.gym_id, []).append(_plan_out(p))

    out = []
    for g in gyms:
        if g.gym_id in by_gym:
            row = _gym_out(g)
            row["plans"] = by_gym[g.gym_id]
            row["cheapest"] = by_gym[g.gym_id][0]["price_monthly"]
            out.append(row)
    out.sort(key=lambda r: r["cheapest"])
    return {"max_price": max_price, "total": len(out), "gyms": out}


@router.get("/gyms/{gym_id}/plans")
def gym_plans(gym_id: str, db: Session = Depends(get_db)):
    gym = db.query(Gym).filter(Gym.gym_id == gym_id).first()
    if not gym:
        raise HTTPException(status_code=404, detail="Gym not found")
    if gym.status == "active" and ensure_default_plans(db, gym):
        db.commit()
    rows = (
        db.query(GymPlan)
        .filter(GymPlan.gym_id == gym_id, GymPlan.is_active.is_(True))
        .order_by(GymPlan.price_monthly.desc())
        .all()
    )
    return [_plan_out(p) for p in rows]


class JoinIn(BaseModel):
    plan_id: str


class VerifyIn(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str


@router.post("/join")
def join_gym(body: JoinIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if _role(user) != "gym_user":
        raise HTTPException(status_code=403, detail="Only members can join a gym")
    if not member_onboarding_status(db.get(MemberProfile, user.user_id))["complete"]:
        raise HTTPException(status_code=409, detail="Complete member onboarding before buying a membership.")
    plan = db.query(GymPlan).filter(GymPlan.plan_id == body.plan_id, GymPlan.is_active.is_(True)).first()
    gym = plan and db.query(Gym).filter(
        Gym.gym_id == plan.gym_id, Gym.status == "active", _active_gym_owner_verified_filter(db)
    ).first()
    if not gym:
        raise HTTPException(status_code=404, detail="Plan is not available")
    joined = db.query(GymMembership.membership_id).filter(
        GymMembership.user_id == user.user_id,
        GymMembership.gym_id == gym.gym_id,
        GymMembership.status == "active",
        GymMembership.ends_at > utc_now(),
    ).first()
    if joined:
        raise HTTPException(status_code=409, detail="You already have an active membership at this gym.")

    # The price always comes from the server's plan, never from the browser.
    amount = Decimal(plan.price_monthly) * _months(plan.duration_days)
    pending = db.query(Payment).filter(
        Payment.user_id == user.user_id,
        Payment.gym_id == gym.gym_id,
        Payment.provider == "razorpay",
        Payment.status == "pending",
    ).all()
    payment = next(
        (p for p in pending
         if is_gym_payment(p) and p.payment_metadata.get("plan_id") == plan.plan_id and p.amount == amount),
        None,
    )
    if not payment:
        payment = Payment(
            payment_id=str(uuid4()),
            user_id=user.user_id,
            gym_id=gym.gym_id,
            amount=amount,
            fee=Decimal("0"),
            net_amount=amount,
            status="pending",
            payment_type="other",
            provider="razorpay",
            is_demo=bool(gym.is_demo),
        )
        order = razorpay_service.create_order(
            amount=amount, receipt=payment.payment_id, notes={"user_id": str(user.user_id), "plan_id": plan.plan_id}
        )
        payment.payment_metadata = {
            "kind": GYM_KIND,
            "plan_id": plan.plan_id,
            "plan_name": plan.name,
            "gym_name": gym.name,
            "duration_days": plan.duration_days,
            "razorpay_order_id": order["id"],
            "currency": "INR",
        }
        db.add(payment)
        db.commit()
    return {
        "provider": "razorpay",
        "key_id": razorpay_service.key_id,
        "order_id": payment.payment_metadata["razorpay_order_id"],
        "amount": int(Decimal(payment.amount) * 100),
        "currency": "INR",
        "reference": payment.payment_id,
    }


@router.post("/join/verify/{reference}")
def verify_join(
    reference: str, body: VerifyIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    if _role(user) != "gym_user":
        raise HTTPException(status_code=403, detail="Only members can verify gym memberships")
    payment = db.query(Payment).filter(Payment.payment_id == reference).with_for_update().first()
    if not payment or payment.user_id != user.user_id or not is_gym_payment(payment):
        raise HTTPException(status_code=404, detail="Payment not found")
    if payment.status != "succeeded":
        if not member_onboarding_status(db.get(MemberProfile, user.user_id))["complete"]:
            raise HTTPException(status_code=409, detail="Complete member onboarding before buying a membership.")
        order_id = payment.payment_metadata["razorpay_order_id"]
        if body.razorpay_order_id != order_id or not razorpay_service.verify_payment_signature(
            order_id=order_id, payment_id=body.razorpay_payment_id, signature=body.razorpay_signature
        ):
            raise HTTPException(status_code=400, detail="Invalid Razorpay payment signature.")
        remote = razorpay_service.fetch_payment(body.razorpay_payment_id)
        if (
            remote.get("order_id") != order_id
            or remote.get("id") != body.razorpay_payment_id
            or remote.get("amount") != int(Decimal(payment.amount) * 100)
            or remote.get("currency") != "INR"
        ):
            raise HTTPException(status_code=400, detail="Razorpay payment does not match this order.")
        if remote.get("status") != "success":
            return {"status": "pending"}
        duplicate = db.query(Payment.payment_id).filter(
            Payment.provider == "razorpay",
            Payment.provider_payment_id == body.razorpay_payment_id,
            Payment.payment_id != payment.payment_id,
        ).first()
        if duplicate:
            raise HTTPException(status_code=409, detail="Razorpay payment is already recorded.")
        payment.status = "succeeded"
        payment.provider_payment_id = body.razorpay_payment_id
        payment.fee = Decimal(remote.get("fees") or 0) / 100
        payment.net_amount = Decimal(payment.amount) - payment.fee
        payment.succeeded_at = utc_now()
    membership = activate_gym_membership(db, payment)
    db.commit()
    return {"status": "succeeded", "membership_id": membership.membership_id}


@router.get("/my-memberships")
def my_memberships(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = (
        db.query(GymMembership, Gym.name)
        .outerjoin(Gym, Gym.gym_id == GymMembership.gym_id)
        .filter(GymMembership.user_id == user.user_id)
        .order_by(GymMembership.created_at.desc())
        .all()
    )
    return [_membership_out(m, name) for m, name in rows]


@router.post("/memberships/{membership_id}/cancel")
def cancel_membership(membership_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    m = (
        db.query(GymMembership)
        .filter(GymMembership.membership_id == membership_id, GymMembership.user_id == user.user_id)
        .first()
    )
    if not m:
        raise HTTPException(status_code=404, detail="Membership not found")
    if m.status == "cancelled":
        raise HTTPException(status_code=400, detail="Already cancelled")
    m.status = "cancelled"
    db.commit()
    return {"membership_id": m.membership_id, "status": "cancelled"}


# ------------------------------------------------------------ owner tools
class PlanIn(BaseModel):
    gym_id: str
    name: str = Field(..., min_length=2, max_length=60)
    price_monthly: float = Field(..., gt=0, le=100000)
    duration_days: int = Field(30, ge=1, le=730)
    features: List[str] = []


@router.post("/owner/plans")
def owner_add_plan(payload: PlanIn, db: Session = Depends(get_db), owner: User = Depends(owner_required)):
    gym = _owned_gym(db, payload.gym_id, owner)
    p = GymPlan(
        gym_id=gym.gym_id,
        name=payload.name.strip(),
        price_monthly=payload.price_monthly,
        duration_days=payload.duration_days,
        features=[f.strip() for f in payload.features if f.strip()],
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    return _plan_out(p)


@router.delete("/owner/plans/{plan_id}")
def owner_remove_plan(plan_id: str, db: Session = Depends(get_db), owner: User = Depends(owner_required)):
    p = db.query(GymPlan).filter(GymPlan.plan_id == plan_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Plan not found")
    _owned_gym(db, p.gym_id, owner)
    p.is_active = False
    db.commit()
    return {"plan_id": plan_id, "removed": True}


@router.get("/owner/gyms/{gym_id}/members")
def owner_members(gym_id: str, db: Session = Depends(get_db), owner: User = Depends(owner_required)):
    _owned_gym(db, gym_id, owner)
    rows = (
        db.query(GymMembership, User.full_name, User.email)
        .join(User, User.user_id == GymMembership.user_id)
        .filter(GymMembership.gym_id == gym_id)
        .order_by(GymMembership.created_at.desc())
        .limit(200)
        .all()
    )
    out = []
    for m, name, email in rows:
        row = _membership_out(m)
        row.update({"member_name": name, "member_email": email})
        out.append(row)
    active = [r for r in out if r["status"] == "active"]
    return {
        "total": len(out),
        "active": len(active),
        "revenue": round(sum(r["amount_paid"] for r in out if r["status"] != "cancelled"), 2),
        "members": out,
    }


@router.get("/owner/approvals")
def owner_approvals(db: Session = Depends(get_db), owner: User = Depends(owner_required)):
    """Latest admin decision for each of my gyms."""
    gym_ids = [g for (g,) in db.query(Gym.gym_id).filter(Gym.owner_id == owner.user_id).all()]
    result = {}
    if gym_ids:
        rows = (
            db.query(GymApproval)
            .filter(GymApproval.gym_id.in_(gym_ids))
            .order_by(GymApproval.decided_at.asc())
            .all()
        )
        for r in rows:  # ascending, so the last one wins
            result[r.gym_id] = {"decision": r.decision, "reason": r.reason, "decided_at": r.decided_at}
    return result


@router.post("/owner/gyms/{gym_id}/resubmit")
def owner_resubmit(gym_id: str, db: Session = Depends(get_db), owner: User = Depends(owner_required)):
    gym = _owned_gym(db, gym_id, owner)
    if gym.status != "closed":
        raise HTTPException(status_code=400, detail="Only rejected gyms can be resubmitted")
    gym.status = "draft"
    db.add(GymApproval(gym_id=gym.gym_id, decision="resubmitted", reason=None, decided_by=owner.user_id))
    db.commit()
    return {"gym_id": gym.gym_id, "status": gym.status}


# ------------------------------------------------------- admin: approvals
@router.get("/admin/stats")
def admin_stats(db: Session = Depends(get_db), _admin: User = Depends(admin_required)):
    now = utc_now()
    by_status = dict(db.query(Gym.status, func.count(Gym.gym_id)).group_by(Gym.status).all())
    active_members = (
        db.query(func.count(GymMembership.membership_id))
        .filter(GymMembership.status == "active", GymMembership.ends_at > now)
        .scalar()
        or 0
    )
    revenue = (
        db.query(func.coalesce(func.sum(GymMembership.amount_paid), 0))
        .filter(GymMembership.status != "cancelled")
        .scalar()
        or 0
    )
    return {
        "users": db.query(func.count(User.user_id)).scalar() or 0,
        "gyms_active": by_status.get("active", 0),
        "gyms_pending": by_status.get("draft", 0),
        "gyms_rejected": by_status.get("closed", 0),
        "memberships_active": active_members,
        "memberships_total": db.query(func.count(GymMembership.membership_id)).scalar() or 0,
        "revenue": float(revenue),
    }


@router.get("/admin/gyms")
def admin_gym_queue(
    view: str = Query("pending", pattern="^(pending|approved|rejected)$"),
    db: Session = Depends(get_db),
    _admin: User = Depends(admin_required),
):
    status = {"pending": "draft", "approved": "active", "rejected": "closed"}[view]
    gyms = db.query(Gym).filter(Gym.status == status).order_by(Gym.created_at.desc()).limit(100).all()
    latest = {}
    if gyms:
        rows = (
            db.query(GymApproval)
            .filter(GymApproval.gym_id.in_([g.gym_id for g in gyms]))
            .order_by(GymApproval.decided_at.asc())
            .all()
        )
        for r in rows:
            latest[r.gym_id] = r
    owners = {
        u.user_id: u
        for u in db.query(User).filter(User.user_id.in_([g.owner_id for g in gyms] or [""])).all()
    }
    out = []
    for g in gyms:
        row = _gym_out(g)
        o = owners.get(g.owner_id)
        row["owner_name"] = o.full_name if o else None
        row["owner_email"] = o.email if o else None
        row["contact_phone"] = g.contact_phone
        row["created_at"] = g.created_at
        d = latest.get(g.gym_id)
        row["last_decision"] = d.decision if d else None
        row["last_reason"] = d.reason if d else None
        out.append(row)
    return out


class RejectIn(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)


@router.post("/admin/gyms/{gym_id}/approve")
def admin_approve_gym(gym_id: str, db: Session = Depends(get_db), admin: User = Depends(admin_required)):
    gym = db.query(Gym).filter(Gym.gym_id == gym_id).first()
    if not gym:
        raise HTTPException(status_code=404, detail="Gym not found")
    if gym.status == "active":
        raise HTTPException(status_code=400, detail="Gym is already approved")

    # The public gym list also requires an approved owner verification, so
    # approving the registration marks the owner as verified too.
    verified = (
        db.query(VerificationApplication.application_id)
        .filter(
            VerificationApplication.applicant_type == "gym_owner",
            VerificationApplication.applicant_id == gym.owner_id,
            VerificationApplication.status == "approved",
        )
        .first()
    )
    if not verified:
        db.add(
            VerificationApplication(
                applicant_type="gym_owner",
                applicant_id=gym.owner_id,
                status="approved",
                reviewed_at=utc_now(),
                reviewed_by=admin.user_id,
                admin_notes="Approved together with gym registration.",
            )
        )

    gym.status = "active"
    ensure_default_plans(db, gym)
    db.add(GymApproval(gym_id=gym.gym_id, decision="approved", reason=None, decided_by=admin.user_id))
    db.commit()
    return {"gym_id": gym.gym_id, "status": gym.status}


@router.post("/admin/gyms/{gym_id}/reject")
def admin_reject_gym(gym_id: str, payload: RejectIn, db: Session = Depends(get_db), admin: User = Depends(admin_required)):
    gym = db.query(Gym).filter(Gym.gym_id == gym_id).first()
    if not gym:
        raise HTTPException(status_code=404, detail="Gym not found")
    gym.status = "closed"
    db.add(GymApproval(gym_id=gym.gym_id, decision="rejected", reason=payload.reason.strip(), decided_by=admin.user_id))
    db.commit()
    return {"gym_id": gym.gym_id, "status": gym.status}


@router.get("/admin/memberships")
def admin_memberships(limit: int = 100, db: Session = Depends(get_db), _admin: User = Depends(admin_required)):
    rows = (
        db.query(GymMembership, Gym.name, User.full_name, User.email)
        .outerjoin(Gym, Gym.gym_id == GymMembership.gym_id)
        .join(User, User.user_id == GymMembership.user_id)
        .order_by(GymMembership.created_at.desc())
        .limit(max(1, min(limit, 300)))
        .all()
    )
    out = []
    for m, gym_name, name, email in rows:
        row = _membership_out(m, gym_name)
        row.update({"member_name": name, "member_email": email})
        out.append(row)
    return out
