"""Gym flow endpoints: gym plans, plan->gyms price search, join a gym,
owner plan/member management and admin approval of newly registered gyms.

Mounted at /api/v1/gymflow (see app/main.py).
"""
import hashlib
import re
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, List, Optional, cast
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, get_db
from app.crud.gym import _active_gym_owner_verified_filter
from app.models.gyms import Gym
from app.models.memberships import GymApproval, GymMembership, GymPlan
from app.models.checkins import Checkin
from app.models.offers import GymCampaign, GymOffer, GymOfferRedemption
from app.models.referrals import (
    GymReferralAttribution,
    GymReferralCreditLedger,
    GymReferralCreditReservation,
    GymReferralProgram,
    ReferralIdentity,
)
from app.models.users import User
from app.models.verifications import VerificationApplication
from app.core.time import utc_now
from app.models.financials import Payment
from app.models.member_profiles import MemberProfile
from app.services.gym_checkout import (
    GYM_KIND,
    activate_gym_membership,
    finalize_offer_payment,
    is_gym_payment,
)
from app.services.gym_offers import (
    RESERVATION_DURATION,
    calculate_offer_price,
    reconcile_expired_redemption,
)
from app.services.gym_referrals import (
    RESERVATION_DURATION as REFERRAL_RESERVATION_DURATION,
    available_credit_paise,
    calculate_referral_discount,
    credit_balance_paise,
    finalize_referral_payment,
    reconcile_expired_credit_reservation,
)
from app.services.gym_campaign_reports import build_campaign_report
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
        "cancelled_at": m.cancelled_at,
        "days_left": max(0, (m.ends_at - now).days) if status == "active" else 0,
        "created_at": m.created_at,
    }


def _payment_metadata(payment: Payment) -> dict[str, Any]:
    return cast(dict[str, Any] | None, payment.payment_metadata) or {}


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


def _public_offer_out(
    offer: GymOffer,
    campaign: GymCampaign,
    gym: Gym,
    cheapest_monthly: Optional[float] = None,
) -> dict[str, Any]:
    if offer.discount_type == "percentage":
        pct = round(offer.discount_value / 100.0, 2)
        badge = f"{int(pct) if pct.is_integer() else pct}% OFF"
    else:
        rupees = round(offer.discount_value / 100.0, 2)
        badge = f"₹{int(rupees) if rupees.is_integer() else rupees} OFF"
    haystack = f"{campaign.name} {offer.code} {campaign.description or ''}".lower()
    if any(k in haystack for k in ("xmas", "christmas", "santa", "jingle", "noel", "wodmas", "holiday", "festive")):
        season = "christmas"
    elif any(k in haystack for k in ("new year", "nye", "ny27", "2027", "resolution")):
        season = "new_year"
    else:
        season = "special"
    return {
        "offer_id": offer.offer_id,
        "campaign_id": campaign.campaign_id,
        "campaign_name": campaign.name,
        "campaign_description": campaign.description,
        "season": season,
        "gym_id": gym.gym_id,
        "gym_name": gym.name,
        "gym_address": gym.address,
        "gym_tier": str(gym.subscription_tier),
        "gym_rating": float(gym.average_rating or 0),
        "cheapest_monthly": cheapest_monthly,
        "code": offer.code,
        "discount_type": offer.discount_type,
        "discount_value": offer.discount_value,
        "badge": badge,
        "starts_at": offer.starts_at,
        "ends_at": offer.ends_at,
    }


@router.get("/offers")
def list_public_offers(
    season: Optional[str] = Query(None, description="Optional filter: christmas | new_year | special"),
    gym_id: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """Active public promotional offers (Christmas, New Year 2027, special drops) across live gyms."""
    now = utc_now()
    query = (
        db.query(GymOffer, GymCampaign, Gym)
        .join(GymCampaign, GymCampaign.campaign_id == GymOffer.campaign_id)
        .join(Gym, Gym.gym_id == GymOffer.gym_id)
        .filter(
            Gym.status == "active",
            _active_gym_owner_verified_filter(db),
            GymCampaign.is_active.is_(True),
            GymOffer.is_active.is_(True),
            GymOffer.starts_at <= now,
            GymOffer.ends_at >= now,
        )
    )
    if gym_id:
        query = query.filter(Gym.gym_id == gym_id)
    rows = query.order_by(GymOffer.ends_at.asc(), Gym.name.asc()).all()
    gym_ids = list({g.gym_id for _, _, g in rows})
    cheapest_map: dict[str, float] = {}
    if gym_ids:
        for gid, min_price in (
            db.query(GymPlan.gym_id, func.min(GymPlan.price_monthly))
            .filter(GymPlan.gym_id.in_(gym_ids), GymPlan.is_active.is_(True))
            .group_by(GymPlan.gym_id)
            .all()
        ):
            cheapest_map[gid] = float(min_price)
    offers = [_public_offer_out(o, c, g, cheapest_map.get(g.gym_id)) for o, c, g in rows]
    if season and season.strip().lower() in {"christmas", "new_year", "special"}:
        want = season.strip().lower()
        offers = [o for o in offers if o["season"] == want]
    offers = offers[:limit]
    return {"total": len(offers), "offers": offers}


@router.get("/gyms/{gym_id}/offers")
def list_gym_public_offers(gym_id: str, db: Session = Depends(get_db)):
    """Active public promotional offers for a single gym."""
    gym = db.query(Gym).filter(Gym.gym_id == gym_id).first()
    if not gym:
        raise HTTPException(status_code=404, detail="Gym not found")
    now = utc_now()
    rows = (
        db.query(GymOffer, GymCampaign)
        .join(GymCampaign, GymCampaign.campaign_id == GymOffer.campaign_id)
        .filter(
            GymOffer.gym_id == gym_id,
            GymCampaign.is_active.is_(True),
            GymOffer.is_active.is_(True),
            GymOffer.starts_at <= now,
            GymOffer.ends_at >= now,
        )
        .order_by(GymOffer.ends_at.asc())
        .all()
    )
    min_price_row = (
        db.query(func.min(GymPlan.price_monthly))
        .filter(GymPlan.gym_id == gym_id, GymPlan.is_active.is_(True))
        .scalar()
    )
    cheapest = float(min_price_row) if min_price_row is not None else None
    return [_public_offer_out(o, c, gym, cheapest) for o, c in rows]


class JoinIn(BaseModel):
    plan_id: str
    offer_code: Optional[str] = Field(None, min_length=3, max_length=32)
    referral_code: Optional[str] = Field(None, min_length=3, max_length=16)
    use_credit: bool = False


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
    if not plan:
        raise HTTPException(status_code=404, detail="Plan is not available")
    plan_id = cast(str, plan.plan_id)
    plan_name = cast(str, plan.name)
    duration_days = cast(int, plan.duration_days)
    monthly_price = cast(Decimal, plan.price_monthly)
    gym = db.query(Gym).filter(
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

    base_amount = monthly_price * _months(duration_days)
    base_amount_paise = int(base_amount * 100)
    normalized_code = body.offer_code.strip().upper() if body.offer_code else None
    normalized_referral_code = body.referral_code.strip().upper() if body.referral_code else None
    if normalized_code and (normalized_referral_code or body.use_credit):
        raise HTTPException(status_code=400, detail="Only one membership benefit can be used per checkout.")
    if normalized_referral_code and body.use_credit:
        raise HTTPException(status_code=400, detail="Referral discounts and referral credit cannot be combined.")

    referral_attribution: GymReferralAttribution | None = None
    referral_discount_paise = 0
    if normalized_referral_code:
        identity = (
            db.query(ReferralIdentity)
            .filter(ReferralIdentity.referral_code == normalized_referral_code)
            .first()
        )
        if not identity:
            raise HTTPException(status_code=404, detail="Referral code was not found.")
        if identity.user_id == user.user_id:
            raise HTTPException(status_code=400, detail="You cannot use your own referral code.")
        program = (
            db.query(GymReferralProgram)
            .filter(GymReferralProgram.gym_id == gym.gym_id)
            .first()
        )
        if not program or not program.is_active:
            raise HTTPException(status_code=400, detail="This gym's referral program is not active.")
        if not program.invitee_discount_value and not program.referrer_credit_paise:
            raise HTTPException(status_code=400, detail="This gym's referral program has no benefits configured.")
        db.query(User.user_id).filter(User.user_id == user.user_id).with_for_update().first()
        prior_gym_payment = (
            db.query(Payment.payment_id)
            .filter(
                Payment.user_id == user.user_id,
                Payment.gym_id == gym.gym_id,
                Payment.provider == "razorpay",
                Payment.status.in_(("succeeded", "refunded")),
                Payment.payment_metadata["kind"].as_string() == GYM_KIND,
            )
            .first()
        )
        if prior_gym_payment:
            raise HTTPException(
                status_code=409,
                detail="Referral codes are available only for a member's first captured membership payment at this gym.",
            )
        referral_attribution = (
            db.query(GymReferralAttribution)
            .filter(
                GymReferralAttribution.gym_id == gym.gym_id,
                GymReferralAttribution.invitee_user_id == user.user_id,
            )
            .with_for_update(nowait=False)
            .first()
        )
        if referral_attribution and referral_attribution.referrer_user_id != identity.user_id:
            raise HTTPException(status_code=409, detail="A different referral is already attributed to this gym.")
        if not referral_attribution:
            referral_attribution = GymReferralAttribution(
                gym_id=cast(str, gym.gym_id),
                referrer_user_id=identity.user_id,
                invitee_user_id=cast(str, user.user_id),
                referral_code=normalized_referral_code,
                referrer_credit_paise=program.referrer_credit_paise,
                is_demo=bool(gym.is_demo),
            )
            db.add(referral_attribution)
            db.flush()
        referral_discount_paise = calculate_referral_discount(
            program.invitee_discount_type,
            program.invitee_discount_value,
            base_amount_paise,
        )

    active_credit_reservations = (
        db.query(GymReferralCreditReservation, Payment)
        .join(Payment, Payment.payment_id == GymReferralCreditReservation.payment_id)
        .filter(
            GymReferralCreditReservation.user_id == user.user_id,
            GymReferralCreditReservation.gym_id == gym.gym_id,
            GymReferralCreditReservation.status == "reserved",
            Payment.payment_metadata["plan_id"].as_string() == plan_id,
        )
        .all()
    )
    for existing_reservation, existing_payment in active_credit_reservations:
        if existing_reservation.reserved_until > utc_now():
            metadata = _payment_metadata(existing_payment)
            if body.use_credit and metadata.get("checkout_benefit") == "credit":
                return _gym_checkout_out(existing_payment)
            raise HTTPException(
                status_code=409,
                detail="A referral-credit checkout is already in progress for this plan.",
            )
        result = reconcile_expired_credit_reservation(
            db,
            cast(str, existing_reservation.reservation_id),
            razorpay_service=razorpay_service,
        )
        if result != "released":
            raise HTTPException(
                status_code=409,
                detail="The previous referral-credit checkout is being reconciled; retry shortly.",
            )

    credit_amount_paise = 0
    if body.use_credit:
        db.query(User.user_id).filter(User.user_id == user.user_id).with_for_update().first()
        credit_amount_paise = min(
            available_credit_paise(db, user_id=cast(str, user.user_id), gym_id=cast(str, gym.gym_id)),
            max(0, base_amount_paise - 100),
        )
        if credit_amount_paise <= 0:
            raise HTTPException(status_code=409, detail="No referral credit is available for this gym.")

    offer: GymOffer | None = None
    redemption: GymOfferRedemption | None = None
    discount_paise = 0
    payable_paise = base_amount_paise

    active_reservations = (
        db.query(GymOfferRedemption, GymOffer.code, Payment)
        .join(GymOffer, GymOffer.offer_id == GymOfferRedemption.offer_id)
        .join(Payment, Payment.payment_id == GymOfferRedemption.payment_id)
        .filter(
            GymOfferRedemption.user_id == user.user_id,
            GymOffer.gym_id == gym.gym_id,
            GymOfferRedemption.status == "reserved",
            Payment.payment_metadata["plan_id"].as_string() == plan_id,
        )
        .all()
    )
    for existing_redemption, existing_code, existing_payment in active_reservations:
        if normalized_code and normalized_code != existing_code:
            raise HTTPException(
                status_code=409,
                detail="A different offer checkout is already in progress for this plan.",
            )
        if existing_redemption.reserved_until and existing_redemption.reserved_until > utc_now():
            if _payment_metadata(existing_payment).get("razorpay_order_id"):
                return _gym_checkout_out(existing_payment)
            raise HTTPException(
                status_code=409,
                detail="An offer checkout is already being prepared; retry shortly.",
            )
        result = reconcile_expired_redemption(
            db,
            cast(str, existing_redemption.redemption_id),
            razorpay_service=razorpay_service,
        )
        if result != "released":
            raise HTTPException(
                status_code=409,
                detail="The previous offer checkout is being reconciled; retry shortly.",
            )
        joined_after_reconcile = db.query(GymMembership.membership_id).filter(
            GymMembership.user_id == user.user_id,
            GymMembership.gym_id == gym.gym_id,
            GymMembership.status == "active",
            GymMembership.ends_at > utc_now(),
        ).first()
        if joined_after_reconcile:
            raise HTTPException(
                status_code=409,
                detail="A payment completed while the previous offer checkout was being reconciled.",
            )

    if normalized_code:
        offer = (
            db.query(GymOffer)
            .filter(GymOffer.gym_id == gym.gym_id, GymOffer.code == normalized_code)
            .first()
        )
        if not offer:
            raise HTTPException(status_code=404, detail="Offer code not found for this gym.")
        redemption = (
            db.query(GymOfferRedemption)
            .filter(
                GymOfferRedemption.offer_id == offer.offer_id,
                GymOfferRedemption.user_id == user.user_id,
            )
            .with_for_update(nowait=False)
            .first()
        )
        if redemption and redemption.status == "reserved":
            if redemption.reserved_until and redemption.reserved_until > utc_now():
                active_payment = db.get(Payment, redemption.payment_id) if redemption.payment_id else None
                metadata = _payment_metadata(active_payment) if active_payment else {}
                if (
                    active_payment
                    and metadata.get("plan_id") == plan_id
                    and metadata.get("razorpay_order_id")
                ):
                    return _gym_checkout_out(active_payment)
                raise HTTPException(
                    status_code=409,
                    detail="An offer checkout is already being prepared or used.",
                )
            result = reconcile_expired_redemption(
                db, cast(str, redemption.redemption_id), razorpay_service=razorpay_service
            )
            db.expire_all()
            redemption_id = cast(str, redemption.redemption_id)
            redemption = db.get(GymOfferRedemption, redemption_id)
            if result not in {"released"}:
                raise HTTPException(
                    status_code=409,
                    detail="The previous offer checkout is being reconciled; retry shortly.",
                )
        if redemption and redemption.status == "redeemed":
            raise HTTPException(status_code=409, detail="This offer has already been used.")

        campaign = db.get(GymCampaign, offer.campaign_id)
        if not campaign or not campaign.is_active:
            raise HTTPException(status_code=400, detail="This offer is not currently available.")
        discount_paise, payable_paise = calculate_offer_price(
            offer, base_amount_paise, utc_now()
        )
    elif normalized_referral_code:
        discount_paise = referral_discount_paise
        payable_paise -= referral_discount_paise

    if body.use_credit:
        discount_paise = credit_amount_paise
        payable_paise -= credit_amount_paise

    amount = Decimal(payable_paise) / 100
    checkout_benefit = (
        "offer" if offer else
        "referral" if normalized_referral_code else
        "credit" if body.use_credit else
        "none"
    )
    pending = (
        db.query(Payment)
        .filter(
            Payment.user_id == user.user_id,
            Payment.gym_id == gym.gym_id,
            Payment.provider == "razorpay",
            Payment.status == "pending",
        )
        .all()
    )
    payment = next(
        (
            item
            for item in pending
            if is_gym_payment(item)
            and _payment_metadata(item).get("plan_id") == plan_id
            and offer is None
            and _payment_metadata(item).get("offer_id") is None
            and _payment_metadata(item).get("checkout_benefit", "none") == checkout_benefit
            and _payment_metadata(item).get("referral_attribution_id")
            == (referral_attribution.attribution_id if referral_attribution else None)
            and cast(Decimal, item.amount) == amount
            and _payment_metadata(item).get("razorpay_order_id")
        ),
        None,
    )
    if payment:
        return _gym_checkout_out(payment)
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
        payment_metadata={
            "kind": GYM_KIND,
            "plan_id": plan_id,
            "plan_name": plan_name,
            "gym_name": gym.name,
            "duration_days": duration_days,
            "currency": "INR",
            "base_amount_paise": base_amount_paise,
            "discount_paise": discount_paise,
            "quoted_amount_paise": payable_paise,
            "offer_id": offer.offer_id if offer else None,
            "offer_code": normalized_code,
            "checkout_benefit": checkout_benefit,
            "referral_attribution_id": (
                referral_attribution.attribution_id if referral_attribution else None
            ),
            "referral_code": normalized_referral_code,
            "referral_discount_paise": referral_discount_paise,
            "credit_amount_paise": credit_amount_paise,
        },
    )

    if offer:
        now = utc_now()
        try:
            db.add(payment)
            db.flush()
            if redemption:
                redemption.payment_id = payment.payment_id
                redemption.provider_order_id = None
                redemption.status = "reserved"
                redemption.base_amount_paise = base_amount_paise
                redemption.discount_paise = discount_paise
                redemption.payable_paise = payable_paise
                redemption.reserved_until = now + RESERVATION_DURATION
                redemption.next_reconcile_at = redemption.reserved_until
                redemption.reconcile_lock_id = None
                redemption.reconcile_locked_at = None
            else:
                redemption = GymOfferRedemption(
                    offer_id=offer.offer_id,
                    user_id=user.user_id,
                    payment_id=payment.payment_id,
                    base_amount_paise=base_amount_paise,
                    discount_paise=discount_paise,
                    payable_paise=payable_paise,
                    reserved_until=now + RESERVATION_DURATION,
                    next_reconcile_at=now + RESERVATION_DURATION,
                    is_demo=bool(gym.is_demo),
                )
                db.add(redemption)
            db.flush()
            setattr(payment, "payment_metadata", {
                **_payment_metadata(payment),
                "offer_redemption_id": redemption.redemption_id,
            })
            db.commit()
        except IntegrityError as error:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail="An offer checkout is already in progress; retry shortly.",
            ) from error

        try:
            order = razorpay_service.create_order(
                amount=amount,
                receipt=cast(str, payment.payment_id),
                notes={
                    "user_id": str(user.user_id),
                    "plan_id": plan_id,
                    "offer_id": offer.offer_id,
                    "discount_paise": str(discount_paise),
                },
            )
        except HTTPException:
            payment = db.get(Payment, payment.payment_id)
            redemption = db.get(GymOfferRedemption, redemption.redemption_id)
            if not payment or not redemption:
                raise HTTPException(status_code=500, detail="Offer checkout reservation was lost.")
            if payment:
                setattr(payment, "status", "failed")
                setattr(payment, "failed_at", utc_now())
                setattr(payment, "failure_code", "razorpay_order_creation_failed")
            if redemption and redemption.status == "reserved":
                redemption.status = "released"
                redemption.reserved_until = None
                redemption.next_reconcile_at = None
            db.commit()
            raise

        payment = db.get(Payment, payment.payment_id)
        redemption = db.get(GymOfferRedemption, redemption.redemption_id)
        if not payment or not redemption:
            raise HTTPException(status_code=500, detail="Offer checkout reservation was lost.")
        metadata = dict(_payment_metadata(payment))
        metadata["razorpay_order_id"] = order["id"]
        setattr(payment, "payment_metadata", metadata)
        redemption.provider_order_id = order["id"]
        db.commit()
    elif body.use_credit:
        now = utc_now()
        reservation = GymReferralCreditReservation(
            user_id=cast(str, user.user_id),
            gym_id=cast(str, gym.gym_id),
            payment_id=cast(str, payment.payment_id),
            amount_paise=credit_amount_paise,
            reserved_until=now + REFERRAL_RESERVATION_DURATION,
            next_reconcile_at=now + REFERRAL_RESERVATION_DURATION,
            is_demo=bool(gym.is_demo),
        )
        db.add(payment)
        db.add(reservation)
        db.flush()
        metadata = dict(_payment_metadata(payment))
        metadata["credit_reservation_id"] = reservation.reservation_id
        setattr(payment, "payment_metadata", metadata)
        try:
            db.commit()
        except IntegrityError as error:
            db.rollback()
            raise HTTPException(
                status_code=409, detail="Referral credit is already reserved for another checkout."
            ) from error
        try:
            order = razorpay_service.create_order(
                amount=amount,
                receipt=cast(str, payment.payment_id),
                notes={"user_id": str(user.user_id), "plan_id": plan_id, "credit_paise": str(credit_amount_paise)},
            )
        except HTTPException:
            payment = db.get(Payment, payment.payment_id)
            failed_reservation = db.get(
                GymReferralCreditReservation, reservation.reservation_id
            )
            if payment:
                setattr(payment, "status", "failed")
                setattr(payment, "failed_at", utc_now())
                setattr(payment, "failure_code", "razorpay_order_creation_failed")
            if failed_reservation and failed_reservation.status == "reserved":
                failed_reservation.status = "released"
                failed_reservation.next_reconcile_at = None
            db.commit()
            raise
        payment = db.get(Payment, payment.payment_id)
        persisted_reservation = db.get(
            GymReferralCreditReservation, reservation.reservation_id
        )
        if not payment or not persisted_reservation:
            raise HTTPException(status_code=500, detail="Referral credit reservation was lost.")
        metadata = dict(_payment_metadata(payment))
        metadata["razorpay_order_id"] = order["id"]
        setattr(payment, "payment_metadata", metadata)
        persisted_reservation.provider_order_id = order["id"]
        db.commit()
    else:
        order = razorpay_service.create_order(
            amount=amount,
            receipt=cast(str, payment.payment_id),
            notes={
                "user_id": str(user.user_id),
                "plan_id": plan_id,
                "referral_code": normalized_referral_code or "",
            },
        )
        setattr(payment, "payment_metadata", {
            **_payment_metadata(payment),
            "razorpay_order_id": order["id"],
        })
        db.add(payment)
        db.commit()

    return _gym_checkout_out(payment)


def _gym_checkout_out(payment: Payment) -> dict:
    metadata = _payment_metadata(payment)
    return {
        "provider": "razorpay",
        "key_id": razorpay_service.key_id,
        "order_id": metadata["razorpay_order_id"],
        "amount": int(cast(Decimal, payment.amount) * 100),
        "currency": "INR",
        "reference": cast(str, payment.payment_id),
        "base_amount": metadata.get("base_amount_paise"),
        "discount_amount": metadata.get("discount_paise", 0),
        "offer_code": metadata.get("offer_code"),
        "referral_code": metadata.get("referral_code"),
        "credit_amount": metadata.get("credit_amount_paise", 0),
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
    if payment.status == "refunded":
        raise HTTPException(status_code=409, detail="This payment has been refunded.")
    if payment.status != "succeeded":
        if not member_onboarding_status(db.get(MemberProfile, user.user_id))["complete"]:
            raise HTTPException(status_code=409, detail="Complete member onboarding before buying a membership.")
        metadata = _payment_metadata(payment)
        order_id = cast(str, metadata["razorpay_order_id"])
        if body.razorpay_order_id != order_id or not razorpay_service.verify_payment_signature(
            order_id=order_id, payment_id=body.razorpay_payment_id, signature=body.razorpay_signature
        ):
            raise HTTPException(status_code=400, detail="Invalid Razorpay payment signature.")
        remote = razorpay_service.fetch_payment(body.razorpay_payment_id)
        if (
            remote.get("order_id") != order_id
            or remote.get("id") != body.razorpay_payment_id
            or remote.get("amount") != int(cast(Decimal, payment.amount) * 100)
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
        fee = Decimal(remote.get("fees") or 0) / 100
        setattr(payment, "status", "succeeded")
        setattr(payment, "provider_payment_id", body.razorpay_payment_id)
        setattr(payment, "fee", fee)
        setattr(payment, "net_amount", cast(Decimal, payment.amount) - fee)
        setattr(payment, "succeeded_at", utc_now())
        finalize_referral_payment(db, payment)
        finalize_offer_payment(db, payment)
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


@router.get("/my-referral-code")
def my_referral_code(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if _role(user) != "gym_user":
        raise HTTPException(status_code=403, detail="Only members have referral codes")
    identity = db.get(ReferralIdentity, cast(str, user.user_id))
    if identity:
        return {"referral_code": identity.referral_code}
    for _ in range(3):
        identity = ReferralIdentity(
            user_id=cast(str, user.user_id),
            referral_code=uuid4().hex[:10].upper(),
            is_demo=bool(user.is_demo),
        )
        db.add(identity)
        try:
            db.commit()
            return {"referral_code": identity.referral_code}
        except IntegrityError:
            db.rollback()
            identity = db.get(ReferralIdentity, cast(str, user.user_id))
            if identity:
                return {"referral_code": identity.referral_code}
    raise HTTPException(status_code=503, detail="Could not create a referral code; retry shortly.")


@router.get("/my-referral-credit")
def my_referral_credit(
    gym_id: str = Query(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if _role(user) != "gym_user":
        raise HTTPException(status_code=403, detail="Only members can view referral credit")
    balance = credit_balance_paise(
        db,
        user_id=cast(str, user.user_id),
        gym_id=gym_id,
    )
    reserved = (
        db.query(func.coalesce(func.sum(GymReferralCreditReservation.amount_paise), 0))
        .filter(
            GymReferralCreditReservation.user_id == user.user_id,
            GymReferralCreditReservation.gym_id == gym_id,
            GymReferralCreditReservation.status == "reserved",
        )
        .scalar()
    )
    available = available_credit_paise(
        db,
        user_id=cast(str, user.user_id),
        gym_id=gym_id,
    )
    displayed_balance = (
        max(balance, available + int(reserved or 0))
        if int(reserved or 0) > 0
        else balance
    )
    return {
        "gym_id": gym_id,
        "balance_paise": displayed_balance,
        "reserved_paise": int(reserved or 0),
        "available_paise": available,
    }


@router.post("/memberships/{membership_id}/cancel")
def cancel_membership(membership_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if _role(user) != "gym_user":
        raise HTTPException(status_code=403, detail="Only members can cancel memberships")
    m = (
        db.query(GymMembership)
        .filter(GymMembership.membership_id == membership_id, GymMembership.user_id == user.user_id)
        .with_for_update(nowait=False)
        .first()
    )
    if not m:
        raise HTTPException(status_code=404, detail="Membership not found")
    if m.status == "cancelled":
        raise HTTPException(status_code=400, detail="Already cancelled")
    setattr(m, "status", "cancelled")
    setattr(m, "cancelled_at", utc_now())
    db.commit()
    return {"membership_id": m.membership_id, "status": "cancelled"}


@router.post("/memberships/{membership_id}/renew")
def renew_membership(
    membership_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if _role(user) != "gym_user":
        raise HTTPException(status_code=403, detail="Only members can renew memberships")
    if not member_onboarding_status(db.get(MemberProfile, user.user_id))["complete"]:
        raise HTTPException(status_code=409, detail="Complete member onboarding before renewing.")
    membership = (
        db.query(GymMembership)
        .filter(
            GymMembership.membership_id == membership_id,
            GymMembership.user_id == user.user_id,
        )
        .first()
    )
    if not membership:
        raise HTTPException(status_code=404, detail="Membership not found")
    plan = (
        db.query(GymPlan)
        .filter(
            GymPlan.plan_id == membership.plan_id,
            GymPlan.gym_id == membership.gym_id,
            GymPlan.is_active.is_(True),
        )
        .first()
    )
    gym = db.query(Gym).filter(
        Gym.gym_id == membership.gym_id,
        Gym.status == "active",
        _active_gym_owner_verified_filter(db),
    ).first()
    if not plan or not gym:
        raise HTTPException(status_code=409, detail="This membership plan is no longer available")

    pending_payments = (
        db.query(Payment)
        .filter(
            Payment.user_id == user.user_id,
            Payment.gym_id == membership.gym_id,
            Payment.provider == "razorpay",
            Payment.status == "pending",
        )
        .all()
    )
    for pending in pending_payments:
        metadata = _payment_metadata(pending)
        if (
            metadata.get("kind") == GYM_KIND
            and metadata.get("renewal_of_membership_id") == membership_id
            and metadata.get("razorpay_order_id")
        ):
            return _gym_checkout_out(pending)

    duration_days = cast(int, plan.duration_days)
    amount = cast(Decimal, plan.price_monthly) * _months(duration_days)
    payment = Payment(
        payment_id=str(uuid4()),
        user_id=cast(str, user.user_id),
        gym_id=cast(str, gym.gym_id),
        amount=amount,
        fee=Decimal("0"),
        net_amount=amount,
        status="pending",
        payment_type="other",
        provider="razorpay",
        is_demo=bool(gym.is_demo),
        payment_metadata={
            "kind": GYM_KIND,
            "plan_id": plan.plan_id,
            "plan_name": plan.name,
            "gym_name": gym.name,
            "duration_days": duration_days,
            "currency": "INR",
            "base_amount_paise": int(amount * 100),
            "discount_paise": 0,
            "quoted_amount_paise": int(amount * 100),
            "checkout_benefit": "none",
            "renewal_of_membership_id": membership_id,
        },
    )
    db.add(payment)
    db.commit()
    try:
        order = razorpay_service.create_order(
            amount=amount,
            receipt=cast(str, payment.payment_id),
            notes={
                "user_id": cast(str, user.user_id),
                "plan_id": cast(str, plan.plan_id),
                "renewal_of_membership_id": membership_id,
            },
        )
    except HTTPException:
        persisted = db.get(Payment, payment.payment_id)
        if persisted:
            setattr(persisted, "status", "failed")
            setattr(persisted, "failed_at", utc_now())
            setattr(persisted, "failure_code", "razorpay_order_creation_failed")
            db.commit()
        raise
    persisted = db.get(Payment, payment.payment_id)
    if not persisted:
        raise HTTPException(status_code=500, detail="Renewal payment record was lost")
    metadata = dict(_payment_metadata(persisted))
    metadata["razorpay_order_id"] = order["id"]
    setattr(persisted, "payment_metadata", metadata)
    db.commit()
    return _gym_checkout_out(persisted)


@router.get("/owner/gyms/{gym_id}/operations-report")
def gym_operations_report(
    gym_id: str,
    days: int = Query(default=30, ge=1, le=90),
    db: Session = Depends(get_db),
    user: User = Depends(owner_required),
):
    _owned_gym(db, gym_id, user)
    now = utc_now()
    since = now - timedelta(days=days)
    confirmed = db.query(Checkin).filter(
        Checkin.gym_id == gym_id,
        Checkin.status == "confirmed",
    )
    daily = (
        db.query(func.date(Checkin.created_at), func.count(Checkin.checkin_id))
        .filter(
            Checkin.gym_id == gym_id,
            Checkin.status == "confirmed",
            Checkin.created_at >= since,
        )
        .group_by(func.date(Checkin.created_at))
        .order_by(func.date(Checkin.created_at))
        .all()
    )
    return {
        "gym_id": gym_id,
        "active_memberships": db.query(GymMembership.membership_id)
        .filter(
            GymMembership.gym_id == gym_id,
            GymMembership.status == "active",
            GymMembership.ends_at > now,
        )
        .count(),
        "cancelled_memberships": db.query(GymMembership.membership_id)
        .filter(
            GymMembership.gym_id == gym_id,
            GymMembership.status == "cancelled",
        )
        .count(),
        "checkins_total": confirmed.count(),
        "checkins_period": confirmed.filter(Checkin.created_at >= since).count(),
        "daily_checkins": [
            {"date": str(day), "count": count}
            for day, count in daily
        ],
    }


# ------------------------------------------------------------ owner tools
class PlanIn(BaseModel):
    gym_id: str
    name: str = Field(..., min_length=2, max_length=60)
    price_monthly: float = Field(..., gt=0, le=100000)
    duration_days: int = Field(30, ge=1, le=730)
    features: List[str] = []


class CampaignIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    description: Optional[str] = Field(None, max_length=1000)


class OfferIn(BaseModel):
    code: str = Field(..., min_length=3, max_length=32)
    discount_type: str
    percentage_basis_points: Optional[int] = Field(None, ge=1, le=10000)
    amount_paise: Optional[int] = Field(None, ge=1)
    starts_at: datetime
    ends_at: datetime


class ActiveIn(BaseModel):
    is_active: bool


class ReferralProgramIn(BaseModel):
    is_active: bool = True
    invitee_discount_type: Optional[str] = None
    percentage_basis_points: Optional[int] = Field(None, ge=1, le=10000)
    amount_paise: Optional[int] = Field(None, ge=1)
    referrer_credit_paise: int = Field(0, ge=0)
    credit_expiry_days: Optional[int] = Field(None, ge=1, le=90)


def _referral_program_out(program: GymReferralProgram | None, gym_id: str) -> dict:
    return {
        "gym_id": gym_id,
        "is_active": bool(program.is_active) if program else False,
        "invitee_discount_type": program.invitee_discount_type if program else None,
        "invitee_discount_value": program.invitee_discount_value if program else 0,
        "referrer_credit_paise": program.referrer_credit_paise if program else 0,
        "credit_expiry_days": program.credit_expiry_days if program else 90,
    }


@router.get("/owner/gyms/{gym_id}/referral-program")
def owner_get_referral_program(
    gym_id: str,
    db: Session = Depends(get_db),
    owner: User = Depends(owner_required),
):
    _owned_gym(db, gym_id, owner)
    program = db.query(GymReferralProgram).filter(GymReferralProgram.gym_id == gym_id).first()
    return _referral_program_out(program, gym_id)


@router.put("/owner/gyms/{gym_id}/referral-program")
def owner_update_referral_program(
    gym_id: str,
    body: ReferralProgramIn,
    db: Session = Depends(get_db),
    owner: User = Depends(owner_required),
):
    gym = _owned_gym(db, gym_id, owner)
    if body.invitee_discount_type is None:
        if body.percentage_basis_points is not None or body.amount_paise is not None:
            raise HTTPException(status_code=422, detail="Set invitee_discount_type to use a discount.")
        discount_value = 0
    elif body.invitee_discount_type == "percentage":
        if body.percentage_basis_points is None or body.amount_paise is not None:
            raise HTTPException(
                status_code=422,
                detail="Percentage discounts require percentage_basis_points only.",
            )
        discount_value = body.percentage_basis_points
    elif body.invitee_discount_type == "fixed":
        if body.amount_paise is None or body.percentage_basis_points is not None:
            raise HTTPException(status_code=422, detail="Fixed discounts require amount_paise only.")
        discount_value = body.amount_paise
    else:
        raise HTTPException(status_code=422, detail="invitee_discount_type must be percentage or fixed.")

    if body.is_active and discount_value == 0 and body.referrer_credit_paise == 0:
        raise HTTPException(status_code=422, detail="An active program needs a discount or referrer credit.")
    program = db.query(GymReferralProgram).filter(GymReferralProgram.gym_id == gym_id).first()
    if not program:
        program = GymReferralProgram(gym_id=gym_id, is_demo=bool(gym.is_demo))
        db.add(program)
    setattr(program, "is_active", body.is_active)
    setattr(program, "invitee_discount_type", body.invitee_discount_type)
    setattr(program, "invitee_discount_value", discount_value)
    setattr(program, "referrer_credit_paise", body.referrer_credit_paise)
    if body.credit_expiry_days is not None:
        setattr(program, "credit_expiry_days", body.credit_expiry_days)
    db.commit()
    db.refresh(program)
    return _referral_program_out(program, gym_id)


@router.get("/owner/gyms/{gym_id}/campaign-report")
def owner_campaign_report(
    gym_id: str,
    db: Session = Depends(get_db),
    owner: User = Depends(owner_required),
):
    _owned_gym(db, gym_id, owner)
    return build_campaign_report(db, [gym_id])


@router.get("/admin/campaign-reports")
def admin_campaign_reports(
    db: Session = Depends(get_db),
    _admin: User = Depends(admin_required),
):
    gym_ids = [gym_id for (gym_id,) in db.query(Gym.gym_id).all()]
    return build_campaign_report(db, gym_ids)


def _campaign_out(campaign: GymCampaign) -> dict:
    return {
        "campaign_id": campaign.campaign_id,
        "gym_id": campaign.gym_id,
        "name": campaign.name,
        "description": campaign.description,
        "is_active": campaign.is_active,
        "created_at": campaign.created_at,
    }


def _offer_out(offer: GymOffer) -> dict:
    return {
        "offer_id": offer.offer_id,
        "campaign_id": offer.campaign_id,
        "gym_id": offer.gym_id,
        "code": offer.code,
        "discount_type": offer.discount_type,
        "discount_value": offer.discount_value,
        "value_unit": "basis_points" if offer.discount_type == "percentage" else "paise",
        "starts_at": offer.starts_at,
        "ends_at": offer.ends_at,
        "is_active": offer.is_active,
    }


@router.post("/owner/gyms/{gym_id}/campaigns")
def owner_create_campaign(
    gym_id: str,
    body: CampaignIn,
    db: Session = Depends(get_db),
    owner: User = Depends(owner_required),
):
    gym = _owned_gym(db, gym_id, owner)
    campaign = GymCampaign(
        gym_id=gym.gym_id,
        created_by=owner.user_id,
        name=body.name.strip(),
        description=body.description.strip() if body.description else None,
        is_demo=bool(gym.is_demo),
    )
    db.add(campaign)
    db.commit()
    db.refresh(campaign)
    return _campaign_out(campaign)


@router.get("/owner/gyms/{gym_id}/campaigns")
def owner_list_campaigns(
    gym_id: str,
    db: Session = Depends(get_db),
    owner: User = Depends(owner_required),
):
    _owned_gym(db, gym_id, owner)
    rows = (
        db.query(GymCampaign)
        .filter(GymCampaign.gym_id == gym_id)
        .order_by(GymCampaign.created_at.desc())
        .all()
    )
    return [_campaign_out(campaign) for campaign in rows]


@router.post("/owner/campaigns/{campaign_id}/offers")
def owner_create_offer(
    campaign_id: str,
    body: OfferIn,
    db: Session = Depends(get_db),
    owner: User = Depends(owner_required),
):
    campaign = db.get(GymCampaign, campaign_id)
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    gym = _owned_gym(db, campaign.gym_id, owner)
    code = body.code.strip().upper()
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{2,31}", code):
        raise HTTPException(status_code=422, detail="Offer codes must use 3-32 letters, digits, _ or -.")
    if body.ends_at <= body.starts_at:
        raise HTTPException(status_code=422, detail="Offer end must be after its start.")
    if body.discount_type == "percentage":
        if body.percentage_basis_points is None or body.amount_paise is not None:
            raise HTTPException(
                status_code=422,
                detail="Percentage offers require percentage_basis_points only.",
            )
        discount_value = body.percentage_basis_points
    elif body.discount_type == "fixed":
        if body.amount_paise is None or body.percentage_basis_points is not None:
            raise HTTPException(status_code=422, detail="Fixed offers require amount_paise only.")
        discount_value = body.amount_paise
    else:
        raise HTTPException(status_code=422, detail="discount_type must be percentage or fixed.")

    offer = GymOffer(
        campaign_id=campaign.campaign_id,
        gym_id=gym.gym_id,
        code=code,
        discount_type=body.discount_type,
        discount_value=discount_value,
        starts_at=body.starts_at,
        ends_at=body.ends_at,
        is_demo=bool(gym.is_demo),
    )
    db.add(offer)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="That offer code already exists for this gym.") from error
    db.refresh(offer)
    return _offer_out(offer)


@router.get("/owner/campaigns/{campaign_id}/offers")
def owner_list_offers(
    campaign_id: str,
    db: Session = Depends(get_db),
    owner: User = Depends(owner_required),
):
    campaign = db.get(GymCampaign, campaign_id)
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    _owned_gym(db, campaign.gym_id, owner)
    rows = (
        db.query(GymOffer)
        .filter(GymOffer.campaign_id == campaign_id)
        .order_by(GymOffer.created_at.desc())
        .all()
    )
    return [_offer_out(offer) for offer in rows]


@router.patch("/owner/offers/{offer_id}")
def owner_update_offer(
    offer_id: str,
    body: ActiveIn,
    db: Session = Depends(get_db),
    owner: User = Depends(owner_required),
):
    offer = db.get(GymOffer, offer_id)
    if not offer:
        raise HTTPException(status_code=404, detail="Offer not found")
    _owned_gym(db, offer.gym_id, owner)
    offer.is_active = body.is_active
    db.commit()
    return _offer_out(offer)


@router.patch("/owner/campaigns/{campaign_id}")
def owner_update_campaign(
    campaign_id: str,
    body: ActiveIn,
    db: Session = Depends(get_db),
    owner: User = Depends(owner_required),
):
    campaign = db.get(GymCampaign, campaign_id)
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    _owned_gym(db, campaign.gym_id, owner)
    campaign.is_active = body.is_active
    db.commit()
    return _campaign_out(campaign)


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
