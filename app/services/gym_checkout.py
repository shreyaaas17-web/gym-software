"""Activates a gym membership once its Razorpay payment is verified."""
from datetime import timedelta
from decimal import Decimal
from typing import Any, cast
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.time import utc_now
from app.models.financials import Invoice, Payment, PaymentReconciliationEvent
from app.models.memberships import GymMembership
from app.models.offers import GymOfferRedemption
from app.models.users import User

GYM_KIND = "gym_membership"


def is_gym_payment(payment: Payment) -> bool:
    metadata = cast(dict[str, Any] | None, payment.payment_metadata)
    return cast(str, payment.provider) == "razorpay" and (metadata or {}).get("kind") == GYM_KIND


def finalize_offer_payment(db: Session, payment: Payment) -> None:
    """Consume the current claim or create an audit item for a late verified capture."""
    metadata: dict[str, Any] = dict(
        cast(dict[str, Any] | None, payment.payment_metadata) or {}
    )
    redemption_id = metadata.get("offer_redemption_id")
    if not redemption_id:
        return

    redemption = (
        db.query(GymOfferRedemption)
        .filter(GymOfferRedemption.redemption_id == redemption_id)
        .with_for_update(nowait=False)
        .populate_existing()
        .first()
    )
    if redemption and redemption.payment_id == payment.payment_id:
        if redemption.status == "redeemed":
            return
        # A capture after release still consumes the claim, but is flagged for review.
        was_released = redemption.status == "released"
        redemption.status = "redeemed"
        redemption.reconcile_lock_id = None
        redemption.reconcile_locked_at = None
        redemption.next_reconcile_at = None
        if not was_released:
            return

    metadata["late_offer_capture_review"] = True
    setattr(payment, "payment_metadata", metadata)
    reference = cast(str | None, payment.provider_payment_id) or cast(str, payment.payment_id)
    event = (
        db.query(PaymentReconciliationEvent)
        .filter(
            PaymentReconciliationEvent.provider == "razorpay",
            PaymentReconciliationEvent.provider_event == "offer.late_capture_review",
            PaymentReconciliationEvent.reference == reference,
        )
        .with_for_update(nowait=False)
        .first()
    )
    if event:
        payload = dict(cast(dict[str, Any] | None, event.payload) or {})
        payload["seen_count"] = int(payload.get("seen_count", 1)) + 1
        payload["last_seen_at"] = utc_now().isoformat()
        setattr(event, "payload", payload)
    else:
        db.add(
            PaymentReconciliationEvent(
                provider="razorpay",
                provider_event="offer.late_capture_review",
                reference=reference,
                status="open",
                payload={
                    "payment_id": payment.payment_id,
                    "order_id": metadata.get("razorpay_order_id"),
                    "offer_id": metadata.get("offer_id"),
                    "redemption_id": redemption_id,
                    "quoted_amount_paise": metadata.get("quoted_amount_paise"),
                    "captured_at": utc_now().isoformat(),
                },
                notes="Verified capture arrived after the local offer reservation was released or replaced.",
            )
        )


def activate_gym_membership(db: Session, payment: Payment) -> GymMembership:
    """Idempotent. The caller must hold a row lock on the payment and commit."""
    existing = db.query(GymMembership).filter(GymMembership.payment_id == payment.payment_id).first()
    if existing:
        return existing

    meta: dict[str, Any] = cast(dict[str, Any] | None, payment.payment_metadata) or {}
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
        amount_paid=Decimal(cast(Decimal, payment.amount)),
        payment_method="razorpay",
        payment_id=payment.payment_id,
        status="active",
        starts_at=starts_at,
        ends_at=starts_at + timedelta(days=int(meta["duration_days"])),
        is_demo=bool(payment.is_demo),
    )
    user = db.get(User, cast(str, payment.user_id))
    if not user:
        raise HTTPException(status_code=409, detail="Cannot activate membership without a member account.")
    invoice = Invoice(
        invoice_number=f"IMP-{now:%Y%m%d}-{uuid4().hex[:12].upper()}",
        user_id=payment.user_id,
        payment_id=payment.payment_id,
        billed_to_name=user.full_name,
        billed_to_email=user.email,
        description=f"Gym membership: {meta.get('gym_name', 'Gym')} - {meta['plan_name']}"[:255],
        amount=Decimal(cast(Decimal, payment.amount)),
        currency="INR",
        issued_at=now,
        is_demo=bool(payment.is_demo),
    )
    db.add_all([membership, invoice])
    db.flush()
    return membership
