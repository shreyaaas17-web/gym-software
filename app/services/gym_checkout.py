"""Activates a gym membership once its Razorpay payment is verified."""
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.time import utc_now
from app.models.financials import Invoice, Payment
from app.models.memberships import GymMembership
from app.models.users import User

GYM_KIND = "gym_membership"


def is_gym_payment(payment: Payment) -> bool:
    return payment.provider == "razorpay" and (payment.payment_metadata or {}).get("kind") == GYM_KIND


def activate_gym_membership(db: Session, payment: Payment) -> GymMembership:
    """Idempotent. The caller must hold a row lock on the payment and commit."""
    existing = db.query(GymMembership).filter(GymMembership.payment_id == payment.payment_id).first()
    if existing:
        return existing

    meta = payment.payment_metadata or {}
    now = utc_now()
    current = (
        db.query(GymMembership)
        .filter(
            GymMembership.user_id == payment.user_id,
            GymMembership.gym_id == payment.gym_id,
            GymMembership.status == "active",
            GymMembership.ends_at > now,
        )
        .order_by(GymMembership.ends_at.desc())
        .first()
    )
    # A second paid order extends the membership instead of overlapping it.
    starts_at = current.ends_at if current else now
    membership = GymMembership(
        user_id=payment.user_id,
        gym_id=payment.gym_id,
        plan_id=meta.get("plan_id"),
        plan_name=meta["plan_name"],
        amount_paid=Decimal(payment.amount),
        payment_method="razorpay",
        payment_id=payment.payment_id,
        status="active",
        starts_at=starts_at,
        ends_at=starts_at + timedelta(days=int(meta["duration_days"])),
        is_demo=bool(payment.is_demo),
    )
    user = db.get(User, payment.user_id)
    invoice = Invoice(
        invoice_number=f"IMP-{now:%Y%m%d}-{uuid4().hex[:12].upper()}",
        user_id=payment.user_id,
        payment_id=payment.payment_id,
        billed_to_name=user.full_name,
        billed_to_email=user.email,
        description=f"Gym membership: {meta.get('gym_name', 'Gym')} - {meta['plan_name']}"[:255],
        amount=Decimal(payment.amount),
        currency="INR",
        issued_at=now,
        is_demo=bool(payment.is_demo),
    )
    db.add_all([membership, invoice])
    db.flush()
    return membership
