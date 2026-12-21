"""Server-side gym offer pricing and expired checkout reconciliation."""
import logging
from datetime import timedelta
from decimal import Decimal
from typing import Any, cast
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import or_, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import Session

from app.core.time import utc_now
from app.models.financials import Payment
from app.models.offers import GymOffer, GymOfferRedemption
from app.services.gym_checkout import activate_gym_membership, finalize_offer_payment
from app.services.razorpay_service import RazorpayService

logger = logging.getLogger(__name__)
RESERVATION_DURATION = timedelta(minutes=30)
RECONCILE_RETRY = timedelta(minutes=1)
RECONCILE_LOCK_LEASE = timedelta(minutes=3)


def calculate_offer_price(offer: GymOffer, base_amount_paise: int, now=None) -> tuple[int, int]:
    now = now or utc_now()
    if base_amount_paise < 100:
        raise HTTPException(status_code=400, detail="Gym plans must cost at least ₹1.")
    if not offer.is_active or not (offer.starts_at <= now < offer.ends_at):
        raise HTTPException(status_code=400, detail="This offer is not currently available.")
    if offer.discount_type == "percentage":
        discount = base_amount_paise * offer.discount_value // 10000
    elif offer.discount_type == "fixed":
        discount = offer.discount_value
    else:
        raise HTTPException(status_code=409, detail="Offer configuration is invalid.")
    discount = min(max(discount, 0), base_amount_paise - 100)
    return discount, base_amount_paise - discount


def reconcile_expired_redemption(
    db: Session,
    redemption_id: str,
    *,
    razorpay_service: RazorpayService,
    worker_id: str | None = None,
) -> str:
    """Reconcile an expired reservation before releasing it; returns its resulting state."""
    worker_id = worker_id or str(uuid4())
    now = utc_now()
    stale_before = now - RECONCILE_LOCK_LEASE
    redemption = db.get(GymOfferRedemption, redemption_id)
    if not redemption or redemption.status != "reserved":
        return redemption.status if redemption else "missing"
    if redemption.reserved_until and redemption.reserved_until > now:
        return "reserved"
    if redemption.next_reconcile_at and redemption.next_reconcile_at > now:
        return "retry"

    claim = db.execute(
        update(GymOfferRedemption)
        .where(
            GymOfferRedemption.redemption_id == redemption_id,
            GymOfferRedemption.status == "reserved",
            or_(
                GymOfferRedemption.reconcile_lock_id.is_(None),
                GymOfferRedemption.reconcile_locked_at.is_(None),
                GymOfferRedemption.reconcile_locked_at <= stale_before,
            ),
            or_(
                GymOfferRedemption.next_reconcile_at.is_(None),
                GymOfferRedemption.next_reconcile_at <= now,
            ),
        )
        .values(reconcile_lock_id=worker_id, reconcile_locked_at=now)
        .execution_options(synchronize_session=False)
    )
    db.commit()
    if cast(CursorResult[Any], claim).rowcount != 1:
        return "busy"

    db.expire_all()
    redemption = db.get(GymOfferRedemption, redemption_id)
    if not redemption or redemption.reconcile_lock_id != worker_id:
        return "busy"
    if not redemption.provider_order_id:
        return _release_redemption(db, redemption, worker_id)

    try:
        order = razorpay_service.fetch_order(redemption.provider_order_id)
        order_payments = razorpay_service.fetch_order_payments(redemption.provider_order_id)
    except HTTPException as error:
        _defer_redemption(db, redemption, worker_id)
        logger.warning(
            "Offer reservation %s retained after provider reconciliation failure: %s",
            redemption_id,
            error.detail,
        )
        return "retry"

    payment = (
        db.query(Payment)
        .filter(
            Payment.provider == "razorpay",
            Payment.payment_metadata["razorpay_order_id"].as_string()
            == redemption.provider_order_id,
        )
        .with_for_update(nowait=False)
        .first()
    )
    payment_amount = Decimal(cast(Decimal, payment.amount)) if payment else None
    order_amount = int(payment_amount * 100) if payment_amount is not None else None
    if (
        order.get("id") != redemption.provider_order_id
        or order_amount is None
        or order.get("amount") != order_amount
        or str(order.get("currency", "")).upper() != "INR"
        or not isinstance(order_payments, list)
    ):
        _defer_redemption(db, redemption, worker_id)
        logger.error("Razorpay order data did not match offer reservation %s", redemption_id)
        return "retry"

    captured = next(
        (
            item
            for item in order_payments
            if str(item.get("status", "")).lower() == "captured"
        ),
        None,
    )
    if captured:
        if (
            payment
            and payment_amount is not None
            and captured.get("order_id") == redemption.provider_order_id
            and captured.get("amount") == order_amount
            and str(captured.get("currency", "")).upper() == "INR"
            and captured.get("id")
        ):
            duplicate = (
                db.query(Payment.payment_id)
                .filter(
                    Payment.provider == "razorpay",
                    Payment.provider_payment_id == str(captured["id"]),
                    Payment.payment_id != payment.payment_id,
                )
                .first()
            )
            if duplicate:
                _defer_redemption(db, redemption, worker_id)
                logger.error(
                    "Razorpay payment %s is already linked to another local payment",
                    captured["id"],
                )
                return "retry"
            setattr(payment, "status", "succeeded")
            setattr(payment, "provider_payment_id", str(captured["id"]))
            fee = Decimal(captured.get("fee") or 0) / 100
            setattr(payment, "fee", fee)
            setattr(payment, "net_amount", payment_amount - fee)
            setattr(payment, "succeeded_at", utc_now())
            setattr(payment, "raw_provider_payload", captured)
            finalize_offer_payment(db, payment)
            activate_gym_membership(db, payment)
            _clear_reconcile_lock(redemption)
            db.commit()
            return "redeemed" if redemption.status == "redeemed" else "captured"
        _defer_redemption(db, redemption, worker_id)
        logger.error("Captured Razorpay payment did not match offer reservation %s", redemption_id)
        return "retry"

    if any(str(item.get("status", "")).lower() == "authorized" for item in order_payments):
        _defer_redemption(db, redemption, worker_id)
        return "authorized"

    return _release_redemption(db, redemption, worker_id)


def _clear_reconcile_lock(redemption: GymOfferRedemption) -> None:
    redemption.reconcile_lock_id = None
    redemption.reconcile_locked_at = None
    redemption.next_reconcile_at = None


def _defer_redemption(
    db: Session, redemption: GymOfferRedemption, worker_id: str
) -> None:
    now = utc_now()
    db.execute(
        update(GymOfferRedemption)
        .where(
            GymOfferRedemption.redemption_id == redemption.redemption_id,
            GymOfferRedemption.status == "reserved",
            GymOfferRedemption.reconcile_lock_id == worker_id,
        )
        .values(
            reconcile_lock_id=None,
            reconcile_locked_at=None,
            next_reconcile_at=now + RECONCILE_RETRY,
        )
        .execution_options(synchronize_session=False)
    )
    db.commit()


def _release_redemption(
    db: Session, redemption: GymOfferRedemption, worker_id: str
) -> str:
    result = db.execute(
        update(GymOfferRedemption)
        .where(
            GymOfferRedemption.redemption_id == redemption.redemption_id,
            GymOfferRedemption.status == "reserved",
            GymOfferRedemption.reconcile_lock_id == worker_id,
        )
        .values(
            status="released",
            reconcile_lock_id=None,
            reconcile_locked_at=None,
            next_reconcile_at=None,
        )
        .execution_options(synchronize_session=False)
    )
    db.commit()
    if cast(CursorResult[Any], result).rowcount == 1:
        db.expire_all()
        return "released"
    db.expire_all()
    current = db.get(GymOfferRedemption, redemption.redemption_id)
    return "captured" if current and current.status == "redeemed" else "busy"


def reconcile_due_redemptions(
    db: Session, *, razorpay_service: RazorpayService, limit: int = 100
) -> dict[str, int]:
    now = utc_now()
    rows = (
        db.query(GymOfferRedemption.redemption_id)
        .filter(
            GymOfferRedemption.status == "reserved",
            GymOfferRedemption.reserved_until <= now,
            or_(
                GymOfferRedemption.next_reconcile_at.is_(None),
                GymOfferRedemption.next_reconcile_at <= now,
            ),
        )
        .order_by(GymOfferRedemption.reserved_until, GymOfferRedemption.redemption_id)
        .limit(limit)
        .all()
    )
    counts = {"checked": 0, "released": 0, "retained": 0, "busy": 0}
    for (redemption_id,) in rows:
        try:
            result = reconcile_expired_redemption(
                db, redemption_id, razorpay_service=razorpay_service
            )
        except Exception:
            # One bad reservation must not stop the others; its lock lease allows a retry.
            db.rollback()
            logger.exception("Offer reservation %s reconciliation failed", redemption_id)
            result = "error"
        counts["checked"] += 1
        if result == "released":
            counts["released"] += 1
        elif result == "busy":
            counts["busy"] += 1
        else:
            counts["retained"] += 1
    return counts
