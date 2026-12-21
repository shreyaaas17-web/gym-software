"""Event ticket payment confirmation and reservation reconciliation."""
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
from app.models.events import GymEvent, GymEventRegistration
from app.models.financials import Payment, PaymentReconciliationEvent
from app.services.razorpay_service import RazorpayService

logger = logging.getLogger(__name__)
EVENT_TICKET_KIND = "gym_event_ticket"
RESERVATION_DURATION = timedelta(minutes=30)
RECONCILE_RETRY = timedelta(minutes=1)
RECONCILE_LOCK_LEASE = timedelta(minutes=3)


def is_event_ticket_payment(payment: Payment) -> bool:
    metadata = cast(dict[str, Any] | None, payment.payment_metadata)
    return (
        cast(str, payment.provider) == "razorpay"
        and (metadata or {}).get("kind") == EVENT_TICKET_KIND
    )


def _record_reconciliation(
    db: Session,
    *,
    event_type: str,
    payment: Payment,
    registration: GymEventRegistration,
    reason: str,
    provider_payment_id: str | None = None,
) -> None:
    reference = cast(str, payment.payment_id)
    item = (
        db.query(PaymentReconciliationEvent)
        .filter(
            PaymentReconciliationEvent.provider == "razorpay",
            PaymentReconciliationEvent.provider_event == event_type,
            PaymentReconciliationEvent.reference == reference,
        )
        .with_for_update(nowait=False)
        .first()
    )
    now = utc_now().isoformat()
    if item:
        payload = dict(cast(dict[str, Any] | None, item.payload) or {})
        payload["seen_count"] = int(payload.get("seen_count", 1)) + 1
        payload["last_seen_at"] = now
        payload["reason"] = reason
        if provider_payment_id:
            payload["provider_payment_id"] = provider_payment_id
        setattr(item, "payload", payload)
        return

    payment_metadata = dict(cast(dict[str, Any] | None, payment.payment_metadata) or {})
    payment_metadata["manual_refund_required"] = True
    payment_metadata["manual_refund_reason"] = reason
    setattr(payment, "payment_metadata", payment_metadata)
    db.add(
        PaymentReconciliationEvent(
            provider="razorpay",
            provider_event=event_type,
            reference=reference,
            status="open",
            payload={
                "seen_count": 1,
                "first_seen_at": now,
                "last_seen_at": now,
                "payment_id": reference,
                "registration_id": registration.registration_id,
                "event_id": registration.event_id,
                "quoted_amount_paise": int(Decimal(cast(Decimal, payment.amount)) * 100),
                "provider_payment_id": provider_payment_id,
                "reason": reason,
            },
            notes="Captured event ticket payment could not be fulfilled; manual refund required.",
        )
    )


def confirm_event_registration(db: Session, payment: Payment) -> GymEventRegistration:
    """Confirm a paid ticket, reclaiming released capacity for late captures."""
    metadata = cast(dict[str, Any] | None, payment.payment_metadata) or {}
    registration_id = metadata.get("registration_id")
    registration = (
        db.query(GymEventRegistration)
        .filter(GymEventRegistration.registration_id == registration_id)
        .with_for_update(nowait=False)
        .first()
    )
    if not registration or registration.payment_id != payment.payment_id:
        raise HTTPException(status_code=409, detail="Event registration does not match payment.")
    if registration.status == "confirmed":
        return registration
    if registration.status == "expired":
        claim = db.execute(
            update(GymEvent)
            .where(
                GymEvent.event_id == registration.event_id,
                GymEvent.status == "published",
                GymEvent.tickets_claimed < GymEvent.ticket_capacity,
            )
            .values(tickets_claimed=GymEvent.tickets_claimed + 1)
            .execution_options(synchronize_session=False)
        )
        if cast(CursorResult[Any], claim).rowcount != 1:
            _record_reconciliation(
                db,
                event_type="event.late_capture_manual_refund",
                payment=payment,
                registration=registration,
                reason="event_cancelled_or_ticket_capacity_unavailable",
                provider_payment_id=cast(str | None, payment.provider_payment_id),
            )
            return registration
    registration.status = "confirmed"
    registration.reserved_until = None
    registration.next_reconcile_at = None
    registration.reconcile_lock_id = None
    registration.reconcile_locked_at = None
    return registration


def _defer_registration(
    db: Session, registration: GymEventRegistration, worker_id: str
) -> None:
    db.execute(
        update(GymEventRegistration)
        .where(
            GymEventRegistration.registration_id == registration.registration_id,
            GymEventRegistration.status == "reserved",
            GymEventRegistration.reconcile_lock_id == worker_id,
        )
        .values(
            reconcile_lock_id=None,
            reconcile_locked_at=None,
            next_reconcile_at=utc_now() + RECONCILE_RETRY,
        )
        .execution_options(synchronize_session=False)
    )
    db.commit()


def _release_registration(
    db: Session,
    registration: GymEventRegistration,
    worker_id: str,
) -> str:
    payment = (
        db.query(Payment)
        .filter(Payment.payment_id == registration.payment_id)
        .with_for_update(nowait=False)
        .first()
    )
    if not payment:
        _defer_registration(db, registration, worker_id)
        return "retry"
    if payment.status in {"succeeded", "refunded"}:
        if payment.status == "succeeded":
            confirm_event_registration(db, payment)
            db.commit()
            db.expire_all()
            current = db.get(GymEventRegistration, registration.registration_id)
            return "captured" if current and current.status == "confirmed" else "manual_refund"
        _defer_registration(db, registration, worker_id)
        return "refunded"

    released = db.execute(
        update(GymEventRegistration)
        .where(
            GymEventRegistration.registration_id == registration.registration_id,
            GymEventRegistration.status == "reserved",
            GymEventRegistration.reconcile_lock_id == worker_id,
        )
        .values(
            status="expired",
            reserved_until=None,
            reconcile_lock_id=None,
            reconcile_locked_at=None,
            next_reconcile_at=None,
        )
        .execution_options(synchronize_session=False)
    )
    if cast(CursorResult[Any], released).rowcount != 1:
        db.commit()
        db.expire_all()
        current = db.get(GymEventRegistration, registration.registration_id)
        if current and current.status == "confirmed":
            return "captured"
        return "busy"

    decremented = db.execute(
        update(GymEvent)
        .where(
            GymEvent.event_id == registration.event_id,
            GymEvent.tickets_claimed > 0,
        )
        .values(tickets_claimed=GymEvent.tickets_claimed - 1)
        .execution_options(synchronize_session=False)
    )
    if cast(CursorResult[Any], decremented).rowcount != 1:
        db.rollback()
        raise RuntimeError(
            f"Ticket claim count could not be decremented for registration {registration.registration_id}"
        )
    db.commit()
    return "released"


def reconcile_expired_event_registration(
    db: Session,
    registration_id: str,
    *,
    razorpay_service: RazorpayService,
    worker_id: str | None = None,
) -> str:
    """Verify provider state before releasing an expired event ticket claim."""
    worker_id = worker_id or str(uuid4())
    now = utc_now()
    stale_before = now - RECONCILE_LOCK_LEASE
    registration = db.get(GymEventRegistration, registration_id)
    if not registration or registration.status != "reserved":
        return registration.status if registration else "missing"
    if not registration.reserved_until or registration.reserved_until > now:
        return "reserved"
    if registration.next_reconcile_at and registration.next_reconcile_at > now:
        return "retry"

    claim = db.execute(
        update(GymEventRegistration)
        .where(
            GymEventRegistration.registration_id == registration_id,
            GymEventRegistration.status == "reserved",
            GymEventRegistration.reserved_until <= now,
            or_(
                GymEventRegistration.reconcile_lock_id.is_(None),
                GymEventRegistration.reconcile_locked_at.is_(None),
                GymEventRegistration.reconcile_locked_at <= stale_before,
            ),
            or_(
                GymEventRegistration.next_reconcile_at.is_(None),
                GymEventRegistration.next_reconcile_at <= now,
            ),
        )
        .values(reconcile_lock_id=worker_id, reconcile_locked_at=now)
        .execution_options(synchronize_session=False)
    )
    db.commit()
    if cast(CursorResult[Any], claim).rowcount != 1:
        return "busy"

    db.expire_all()
    registration = db.get(GymEventRegistration, registration_id)
    if not registration or registration.reconcile_lock_id != worker_id:
        return "busy"
    payment = (
        db.query(Payment)
        .filter(Payment.payment_id == registration.payment_id)
        .first()
    )
    if not payment or not is_event_ticket_payment(payment):
        if payment:
            _record_reconciliation(
                db,
                event_type="event.reservation_payment_mismatch",
                payment=payment,
                registration=registration,
                reason="reservation_payment_missing_or_not_event_ticket",
            )
        _defer_registration(db, registration, worker_id)
        logger.error("Event registration %s has no valid ticket payment", registration_id)
        return "retry"
    metadata = dict(cast(dict[str, Any] | None, payment.payment_metadata) or {})
    order_id = metadata.get("razorpay_order_id")
    if not order_id:
        _defer_registration(db, registration, worker_id)
        return "retry"
    expected_amount = int(Decimal(cast(Decimal, payment.amount)) * 100)
    db.commit()

    try:
        order = razorpay_service.fetch_order(str(order_id))
        order_payments = razorpay_service.fetch_order_payments(str(order_id))
    except HTTPException as error:
        _defer_registration(db, registration, worker_id)
        logger.warning(
            "Event registration %s retained after Razorpay check failed: %s",
            registration_id,
            error.detail,
        )
        return "retry"

    if (
        order.get("id") != order_id
        or order.get("amount") != expected_amount
        or str(order.get("currency", "")).upper() != "INR"
        or not isinstance(order_payments, list)
    ):
        _defer_registration(db, registration, worker_id)
        logger.error("Razorpay order data did not match event registration %s", registration_id)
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
        payment = (
            db.query(Payment)
            .filter(Payment.payment_id == registration.payment_id)
            .with_for_update(nowait=False)
            .first()
        )
        if not payment:
            _defer_registration(db, registration, worker_id)
            return "retry"
        if (
            captured.get("order_id") != order_id
            or captured.get("amount") != expected_amount
            or str(captured.get("currency", "")).upper() != "INR"
            or not captured.get("id")
        ):
            _record_reconciliation(
                db,
                event_type="event.captured_payment_review",
                payment=payment,
                registration=registration,
                reason="captured_payment_order_amount_or_currency_mismatch",
                provider_payment_id=str(captured.get("id") or ""),
            )
            _defer_registration(db, registration, worker_id)
            return "retry"

        provider_payment_id = str(captured["id"])
        duplicate = (
            db.query(Payment.payment_id)
            .filter(
                Payment.provider == "razorpay",
                Payment.provider_payment_id == provider_payment_id,
                Payment.payment_id != payment.payment_id,
            )
            .first()
        )
        if duplicate:
            _record_reconciliation(
                db,
                event_type="event.duplicate_payment_review",
                payment=payment,
                registration=registration,
                reason="captured_payment_already_linked_to_another_local_payment",
                provider_payment_id=provider_payment_id,
            )
            _defer_registration(db, registration, worker_id)
            return "retry"
        if payment.status not in {"succeeded", "refunded"}:
            fee = Decimal(captured.get("fee") or 0) / 100
            setattr(payment, "status", "succeeded")
            setattr(payment, "provider_payment_id", provider_payment_id)
            setattr(payment, "fee", fee)
            setattr(
                payment,
                "net_amount",
                Decimal(cast(Decimal, payment.amount)) - fee,
            )
            setattr(payment, "succeeded_at", utc_now())
            setattr(payment, "raw_provider_payload", captured)
        if payment.status == "refunded":
            _defer_registration(db, registration, worker_id)
            return "refunded"
        confirm_event_registration(db, payment)
        db.commit()
        db.expire_all()
        current = db.get(GymEventRegistration, registration_id)
        return "captured" if current and current.status == "confirmed" else "manual_refund"

    if any(str(item.get("status", "")).lower() == "authorized" for item in order_payments):
        _defer_registration(db, registration, worker_id)
        return "authorized"
    if str(order.get("status", "")).lower() == "paid":
        _defer_registration(db, registration, worker_id)
        logger.error("Razorpay order %s is paid but has no captured payment", order_id)
        return "retry"

    return _release_registration(db, registration, worker_id)


def reconcile_due_event_registrations(
    db: Session,
    *,
    razorpay_service: RazorpayService,
    limit: int = 100,
) -> dict[str, int]:
    now = utc_now()
    rows = (
        db.query(GymEventRegistration.registration_id)
        .filter(
            GymEventRegistration.status == "reserved",
            GymEventRegistration.reserved_until <= now,
            or_(
                GymEventRegistration.next_reconcile_at.is_(None),
                GymEventRegistration.next_reconcile_at <= now,
            ),
        )
        .order_by(
            GymEventRegistration.reserved_until,
            GymEventRegistration.registration_id,
        )
        .limit(limit)
        .all()
    )
    counts = {"checked": 0, "released": 0, "retained": 0, "busy": 0}
    for (registration_id,) in rows:
        try:
            result = reconcile_expired_event_registration(
                db,
                registration_id,
                razorpay_service=razorpay_service,
            )
        except Exception:
            db.rollback()
            logger.exception("Event registration %s reconciliation failed", registration_id)
            result = "error"
        counts["checked"] += 1
        if result == "released":
            counts["released"] += 1
        elif result == "busy":
            counts["busy"] += 1
        else:
            counts["retained"] += 1
    return counts
