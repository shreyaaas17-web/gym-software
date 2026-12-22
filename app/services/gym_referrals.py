"""Referral credit accounting and verified Razorpay refund processing."""
import logging
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, cast
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import func, or_, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import Session

from app.core.time import utc_now
from app.models.financials import Payment, PaymentReconciliationEvent
from app.models.memberships import GymMembership
from app.models.referrals import (
    GymReferralAttribution,
    GymReferralCreditLedger,
    GymReferralCreditReservation,
    GymReferralProgram,
    PaymentRefund,
)
from app.models.users import User
from app.services.gym_checkout import activate_gym_membership
from app.services.razorpay_service import RazorpayService

logger = logging.getLogger(__name__)
RESERVATION_DURATION = timedelta(minutes=30)
RECONCILE_RETRY = timedelta(minutes=1)
RECONCILE_LOCK_LEASE = timedelta(minutes=3)


def calculate_referral_discount(
    discount_type: str | None, discount_value: int, base_amount_paise: int
) -> int:
    if base_amount_paise < 100:
        raise HTTPException(status_code=400, detail="Gym plans must cost at least ₹1.")
    if not discount_type or discount_value <= 0:
        return 0
    if discount_type == "percentage":
        discount = base_amount_paise * discount_value // 10000
    elif discount_type == "fixed":
        discount = discount_value
    else:
        raise HTTPException(status_code=409, detail="Referral program configuration is invalid.")
    return min(max(discount, 0), base_amount_paise - 100)


def available_credit_paise(db: Session, *, user_id: str, gym_id: str) -> int:
    balance, _ = _credit_lot_state(
        db,
        user_id=user_id,
        gym_id=gym_id,
        include_reservations=True,
    )
    return max(0, balance)


def credit_balance_paise(db: Session, *, user_id: str, gym_id: str) -> int:
    balance, _ = _credit_lot_state(
        db,
        user_id=user_id,
        gym_id=gym_id,
        include_reservations=False,
    )
    return balance


def _credit_lot_state(
    db: Session,
    *,
    user_id: str,
    gym_id: str,
    include_reservations: bool,
    now: datetime | None = None,
) -> tuple[int, dict[str, int]]:
    now = now or utc_now()
    events: list[tuple[datetime, int, str, int, datetime | None]] = []
    entries = (
        db.query(GymReferralCreditLedger)
        .filter(
            GymReferralCreditLedger.user_id == user_id,
            GymReferralCreditLedger.gym_id == gym_id,
            GymReferralCreditLedger.entry_type != "expired",
            GymReferralCreditLedger.created_at <= now,
        )
        .order_by(GymReferralCreditLedger.created_at, GymReferralCreditLedger.ledger_id)
        .all()
    )
    for entry in entries:
        amount = int(cast(int, entry.amount_delta_paise))
        events.append(
            (
                cast(datetime, entry.created_at),
                0 if amount > 0 else 1,
                cast(str, entry.ledger_id),
                amount,
                cast(datetime | None, entry.expires_at),
            )
        )
    if include_reservations:
        reservations = (
            db.query(GymReferralCreditReservation)
            .filter(
                GymReferralCreditReservation.user_id == user_id,
                GymReferralCreditReservation.gym_id == gym_id,
                GymReferralCreditReservation.status == "reserved",
                GymReferralCreditReservation.created_at <= now,
            )
            .all()
        )
        for reservation in reservations:
            events.append(
                (
                    cast(datetime, reservation.created_at),
                    1,
                    cast(str, reservation.reservation_id),
                    -int(cast(int, reservation.amount_paise)),
                    None,
                )
            )
    events.sort(key=lambda event: (event[0], event[1], event[2]))

    lots: list[dict[str, Any]] = []
    expired: dict[str, int] = {}
    debt = 0

    def remove_expired(before: datetime) -> None:
        nonlocal lots
        current: list[dict[str, Any]] = []
        for lot in lots:
            expires_at = cast(datetime | None, lot["expires_at"])
            if expires_at is not None and expires_at <= before:
                expired[cast(str, lot["ledger_id"])] = int(lot["remaining"])
            else:
                current.append(lot)
        lots = current

    for event_at, _, ledger_id, amount, expires_at in events:
        remove_expired(event_at)
        if amount > 0:
            repaid = min(debt, amount)
            debt -= repaid
            remaining = amount - repaid
            if remaining:
                lots.append(
                    {
                        "ledger_id": ledger_id,
                        "created_at": event_at,
                        "expires_at": expires_at,
                        "remaining": remaining,
                    }
                )
            continue

        debit = -amount
        for lot in lots:
            used = min(int(lot["remaining"]), debit)
            lot["remaining"] = int(lot["remaining"]) - used
            debit -= used
            if debit == 0:
                break
        if debit:
            debt += debit
        lots = [lot for lot in lots if int(lot["remaining"]) > 0]

    remove_expired(now)
    balance = sum(int(lot["remaining"]) for lot in lots) - debt
    return balance, expired


def referral_credit_expiry_days(db: Session, *, gym_id: str) -> int:
    program = (
        db.query(GymReferralProgram)
        .filter(GymReferralProgram.gym_id == gym_id)
        .first()
    )
    return int(cast(int, program.credit_expiry_days)) if program else 90


def expire_due_referral_credits(db: Session, *, limit: int = 100) -> dict[str, int]:
    now = utc_now()
    due_ids = (
        db.query(GymReferralCreditLedger.ledger_id)
        .filter(
            GymReferralCreditLedger.entry_type.in_(("earned", "spent_restored")),
            GymReferralCreditLedger.expires_at <= now,
            GymReferralCreditLedger.expiry_processed_at.is_(None),
        )
        .order_by(
            GymReferralCreditLedger.expires_at,
            GymReferralCreditLedger.ledger_id,
        )
        .limit(limit)
        .all()
    )
    result = {"checked": 0, "expired": 0, "empty": 0, "busy": 0, "deferred": 0}
    for (ledger_id,) in due_ids:
        try:
            source = (
                db.query(GymReferralCreditLedger)
                .filter(GymReferralCreditLedger.ledger_id == ledger_id)
                .first()
            )
            if not source or source.expiry_processed_at is not None:
                result["busy"] += 1
                continue
            db.query(User.user_id).filter(
                User.user_id == source.user_id
            ).with_for_update().first()
            source = (
                db.query(GymReferralCreditLedger)
                .filter(GymReferralCreditLedger.ledger_id == ledger_id)
                .with_for_update(nowait=False)
                .first()
            )
            if not source or source.expiry_processed_at is not None:
                db.rollback()
                result["busy"] += 1
                continue

            active_reservation = (
                db.query(GymReferralCreditReservation.reservation_id)
                .filter(
                    GymReferralCreditReservation.user_id == source.user_id,
                    GymReferralCreditReservation.gym_id == source.gym_id,
                    GymReferralCreditReservation.status == "reserved",
                    GymReferralCreditReservation.created_at < source.expires_at,
                )
                .first()
            )
            if active_reservation:
                db.rollback()
                result["deferred"] += 1
                continue

            _, expired_amounts = _credit_lot_state(
                db,
                user_id=cast(str, source.user_id),
                gym_id=cast(str, source.gym_id),
                include_reservations=True,
                now=now,
            )
            amount = expired_amounts.get(cast(str, source.ledger_id), 0)
            processed_at = utc_now()
            claim = db.execute(
                update(GymReferralCreditLedger)
                .where(
                    GymReferralCreditLedger.ledger_id == source.ledger_id,
                    GymReferralCreditLedger.expiry_processed_at.is_(None),
                )
                .values(expiry_processed_at=processed_at)
                .execution_options(synchronize_session=False)
            )
            if cast(CursorResult[Any], claim).rowcount != 1:
                db.rollback()
                result["busy"] += 1
                continue
            if amount > 0:
                db.add(
                    GymReferralCreditLedger(
                        user_id=source.user_id,
                        gym_id=source.gym_id,
                        attribution_id=source.attribution_id,
                        payment_id=source.payment_id,
                        entry_type="expired",
                        amount_delta_paise=-amount,
                        idempotency_key=f"credit-expiry:{source.ledger_id}",
                        created_at=source.expires_at,
                        is_demo=bool(source.is_demo),
                    )
                )
                result["expired"] += 1
            else:
                result["empty"] += 1
            db.commit()
        except Exception:
            db.rollback()
            logger.exception("Referral credit expiry failed for ledger %s", ledger_id)
            raise
        result["checked"] += 1
    return result


def _record_reconciliation(
    db: Session,
    *,
    event_type: str,
    reference: str,
    notes: str,
    payload: dict[str, Any],
) -> None:
    event = (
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
    if event:
        data = dict(cast(dict[str, Any] | None, event.payload) or {})
        data["seen_count"] = int(data.get("seen_count", 1)) + 1
        data["last_seen_at"] = now
        data["last_event"] = payload
        setattr(event, "payload", data)
        return
    db.add(
        PaymentReconciliationEvent(
            provider="razorpay",
            provider_event=event_type,
            reference=reference,
            status="open",
            payload={"seen_count": 1, "first_seen_at": now, "last_seen_at": now, **payload},
            notes=notes,
        )
    )


def finalize_referral_payment(db: Session, payment: Payment) -> None:
    """Consume credit and award a referral exactly once for the first captured payment."""
    db.query(User.user_id).filter(User.user_id == payment.user_id).with_for_update().first()
    metadata = dict(cast(dict[str, Any] | None, payment.payment_metadata) or {})
    reservation_id = metadata.get("credit_reservation_id")
    if reservation_id:
        reservation = (
            db.query(GymReferralCreditReservation)
            .filter(GymReferralCreditReservation.reservation_id == reservation_id)
            .with_for_update(nowait=False)
            .first()
        )
        if reservation and reservation.status != "spent":
            was_released = reservation.status == "released"
            reservation.status = "spent"
            reservation.reconcile_lock_id = None
            reservation.reconcile_locked_at = None
            reservation.next_reconcile_at = None
            key = f"credit-spend:{payment.payment_id}"
            exists = db.query(GymReferralCreditLedger.ledger_id).filter_by(idempotency_key=key).first()
            if not exists:
                spent_at = utc_now() if was_released else reservation.created_at
                db.add(
                    GymReferralCreditLedger(
                        user_id=reservation.user_id,
                        gym_id=reservation.gym_id,
                        payment_id=payment.payment_id,
                        entry_type="late_debit" if was_released else "spent",
                        amount_delta_paise=-reservation.amount_paise,
                        idempotency_key=key,
                        created_at=spent_at,
                        is_demo=bool(reservation.is_demo),
                    )
                )
            if was_released:
                metadata["late_credit_capture_review"] = True
                _record_reconciliation(
                    db,
                    event_type="referral.credit_late_capture",
                    reference=cast(str, payment.payment_id),
                    notes="A verified capture used a referral credit reservation that had already been released.",
                    payload={
                        "payment_id": payment.payment_id,
                        "credit_amount_paise": reservation.amount_paise,
                        "credit_balance_may_be_negative": True,
                    },
                )

    attribution = (
        db.query(GymReferralAttribution)
        .filter(
            GymReferralAttribution.gym_id == payment.gym_id,
            GymReferralAttribution.invitee_user_id == payment.user_id,
        )
        .with_for_update(nowait=False)
        .populate_existing()
        .first()
    )
    if attribution and attribution.qualified_payment_id is None:
        attribution.qualified_payment_id = payment.payment_id
        attribution.qualified_at = payment.succeeded_at or utc_now()
        if attribution.referrer_credit_paise > 0:
            key = f"referral-earned:{attribution.attribution_id}"
            exists = db.query(GymReferralCreditLedger.ledger_id).filter_by(idempotency_key=key).first()
            if not exists:
                earned_at = payment.succeeded_at or utc_now()
                expiry_days = referral_credit_expiry_days(db, gym_id=attribution.gym_id)
                db.add(
                    GymReferralCreditLedger(
                        user_id=attribution.referrer_user_id,
                        gym_id=attribution.gym_id,
                        attribution_id=attribution.attribution_id,
                        payment_id=payment.payment_id,
                        entry_type="earned",
                        amount_delta_paise=attribution.referrer_credit_paise,
                        idempotency_key=key,
                        created_at=earned_at,
                        expires_at=earned_at + timedelta(days=expiry_days),
                        is_demo=bool(attribution.is_demo),
                    )
                )
    if metadata.get("late_credit_capture_review"):
        setattr(payment, "payment_metadata", metadata)


def _clear_credit_lock(reservation: GymReferralCreditReservation) -> None:
    reservation.reconcile_lock_id = None
    reservation.reconcile_locked_at = None
    reservation.next_reconcile_at = None


def _defer_credit_reservation(
    db: Session, reservation: GymReferralCreditReservation, worker_id: str
) -> None:
    now = utc_now()
    db.execute(
        update(GymReferralCreditReservation)
        .where(
            GymReferralCreditReservation.reservation_id == reservation.reservation_id,
            GymReferralCreditReservation.status == "reserved",
            GymReferralCreditReservation.reconcile_lock_id == worker_id,
        )
        .values(
            reconcile_lock_id=None,
            reconcile_locked_at=None,
            next_reconcile_at=now + RECONCILE_RETRY,
        )
        .execution_options(synchronize_session=False)
    )
    db.commit()


def _release_credit_reservation(
    db: Session, reservation: GymReferralCreditReservation, worker_id: str
) -> str:
    result = db.execute(
        update(GymReferralCreditReservation)
        .where(
            GymReferralCreditReservation.reservation_id == reservation.reservation_id,
            GymReferralCreditReservation.status == "reserved",
            GymReferralCreditReservation.reconcile_lock_id == worker_id,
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
    current = db.get(GymReferralCreditReservation, reservation.reservation_id)
    return "captured" if current and current.status == "spent" else "busy"


def reconcile_expired_credit_reservation(
    db: Session,
    reservation_id: str,
    *,
    razorpay_service: RazorpayService,
    worker_id: str | None = None,
) -> str:
    worker_id = worker_id or str(uuid4())
    now = utc_now()
    stale_before = now - RECONCILE_LOCK_LEASE
    reservation = db.get(GymReferralCreditReservation, reservation_id)
    if not reservation or reservation.status != "reserved":
        return reservation.status if reservation else "missing"
    if reservation.reserved_until > now:
        return "reserved"
    if reservation.next_reconcile_at and reservation.next_reconcile_at > now:
        return "retry"

    claim = db.execute(
        update(GymReferralCreditReservation)
        .where(
            GymReferralCreditReservation.reservation_id == reservation_id,
            GymReferralCreditReservation.status == "reserved",
            or_(
                GymReferralCreditReservation.reconcile_lock_id.is_(None),
                GymReferralCreditReservation.reconcile_locked_at.is_(None),
                GymReferralCreditReservation.reconcile_locked_at <= stale_before,
            ),
            or_(
                GymReferralCreditReservation.next_reconcile_at.is_(None),
                GymReferralCreditReservation.next_reconcile_at <= now,
            ),
        )
        .values(reconcile_lock_id=worker_id, reconcile_locked_at=now)
        .execution_options(synchronize_session=False)
    )
    db.commit()
    if cast(CursorResult[Any], claim).rowcount != 1:
        return "busy"

    db.expire_all()
    reservation = db.get(GymReferralCreditReservation, reservation_id)
    if not reservation or reservation.reconcile_lock_id != worker_id:
        return "busy"
    if not reservation.provider_order_id:
        return _release_credit_reservation(db, reservation, worker_id)

    try:
        order = razorpay_service.fetch_order(reservation.provider_order_id)
        order_payments = razorpay_service.fetch_order_payments(reservation.provider_order_id)
    except HTTPException as error:
        _defer_credit_reservation(db, reservation, worker_id)
        logger.warning(
            "Referral credit reservation %s retained after provider reconciliation failure: %s",
            reservation_id,
            error.detail,
        )
        return "retry"

    payment = (
        db.query(Payment)
        .filter(
            Payment.provider == "razorpay",
            Payment.payment_metadata["razorpay_order_id"].as_string() == reservation.provider_order_id,
        )
        .with_for_update(nowait=False)
        .first()
    )
    payment_amount = Decimal(cast(Decimal, payment.amount)) if payment else None
    order_amount = int(payment_amount * 100) if payment_amount is not None else None
    if (
        order.get("id") != reservation.provider_order_id
        or order_amount is None
        or order.get("amount") != order_amount
        or str(order.get("currency", "")).upper() != "INR"
        or not isinstance(order_payments, list)
    ):
        _defer_credit_reservation(db, reservation, worker_id)
        logger.error("Razorpay order data did not match credit reservation %s", reservation_id)
        return "retry"

    captured = next(
        (item for item in order_payments if str(item.get("status", "")).lower() == "captured"),
        None,
    )
    if captured:
        if (
            payment
            and payment_amount is not None
            and captured.get("order_id") == reservation.provider_order_id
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
                _defer_credit_reservation(db, reservation, worker_id)
                logger.error("Razorpay payment %s is already linked to another payment", captured["id"])
                return "retry"
            if payment.status not in {"succeeded", "refunded"}:
                setattr(payment, "status", "succeeded")
                setattr(payment, "provider_payment_id", str(captured["id"]))
                fee = Decimal(captured.get("fee") or 0) / 100
                setattr(payment, "fee", fee)
                setattr(payment, "net_amount", payment_amount - fee)
                setattr(payment, "succeeded_at", utc_now())
                setattr(payment, "raw_provider_payload", captured)
            if payment.status != "refunded":
                finalize_referral_payment(db, payment)
                activate_gym_membership(db, payment)
            _clear_credit_lock(reservation)
            db.commit()
            return "spent"
        _defer_credit_reservation(db, reservation, worker_id)
        logger.error("Captured Razorpay payment did not match credit reservation %s", reservation_id)
        return "retry"

    if any(str(item.get("status", "")).lower() == "authorized" for item in order_payments):
        _defer_credit_reservation(db, reservation, worker_id)
        return "authorized"

    return _release_credit_reservation(db, reservation, worker_id)


def reconcile_due_credit_reservations(
    db: Session, *, razorpay_service: RazorpayService, limit: int = 100
) -> dict[str, int]:
    now = utc_now()
    rows = (
        db.query(GymReferralCreditReservation.reservation_id)
        .filter(
            GymReferralCreditReservation.status == "reserved",
            GymReferralCreditReservation.reserved_until <= now,
            or_(
                GymReferralCreditReservation.next_reconcile_at.is_(None),
                GymReferralCreditReservation.next_reconcile_at <= now,
            ),
        )
        .order_by(
            GymReferralCreditReservation.reserved_until,
            GymReferralCreditReservation.reservation_id,
        )
        .limit(limit)
        .all()
    )
    counts = {"checked": 0, "released": 0, "retained": 0, "busy": 0}
    for (reservation_id,) in rows:
        try:
            result = reconcile_expired_credit_reservation(
                db, reservation_id, razorpay_service=razorpay_service
            )
        except Exception:
            db.rollback()
            logger.exception("Referral credit reservation %s reconciliation failed", reservation_id)
            result = "error"
        counts["checked"] += 1
        if result == "released":
            counts["released"] += 1
        elif result == "busy":
            counts["busy"] += 1
        else:
            counts["retained"] += 1
    return counts


def _available_unreserved_credit(db: Session, *, user_id: str, gym_id: str) -> int:
    return available_credit_paise(db, user_id=user_id, gym_id=gym_id)


def _apply_refund_credit_adjustments(
    db: Session, *, payment: Payment, total_refunded_paise: int, refund_id: str
) -> None:
    payment_amount_paise = int(Decimal(cast(Decimal, payment.amount)) * 100)
    if payment_amount_paise <= 0:
        return
    lock_user_ids = {cast(str, payment.user_id)}
    referrer_id = (
        db.query(GymReferralAttribution.referrer_user_id)
        .filter(GymReferralAttribution.qualified_payment_id == payment.payment_id)
        .scalar()
    )
    if referrer_id:
        lock_user_ids.add(referrer_id)
    (
        db.query(User.user_id)
        .filter(User.user_id.in_(sorted(lock_user_ids)))
        .order_by(User.user_id)
        .with_for_update()
        .all()
    )

    attribution = (
        db.query(GymReferralAttribution)
        .filter(GymReferralAttribution.qualified_payment_id == payment.payment_id)
        .with_for_update(nowait=False)
        .first()
    )
    if attribution and attribution.referrer_credit_paise:
        target_reversal = (
            attribution.referrer_credit_paise * total_refunded_paise // payment_amount_paise
        )
        remaining_target = max(0, target_reversal - attribution.reward_reversed_paise)
        available = _available_unreserved_credit(
            db, user_id=attribution.referrer_user_id, gym_id=attribution.gym_id
        )
        # Reverse in full; a negative balance is repaid by future credits.
        reversal = remaining_target
        if reversal:
            attribution.reward_reversed_paise += reversal
            db.add(
                GymReferralCreditLedger(
                    user_id=attribution.referrer_user_id,
                    gym_id=attribution.gym_id,
                    attribution_id=attribution.attribution_id,
                    payment_id=payment.payment_id,
                    entry_type="earned_reversed",
                    amount_delta_paise=-reversal,
                    idempotency_key=f"earned-reversal:{refund_id}:{attribution.attribution_id}",
                    is_demo=bool(attribution.is_demo),
                )
            )
        if reversal > available:
            _record_reconciliation(
                db,
                event_type="referral.refund_review",
                reference=refund_id,
                notes="Reversed referral credit was already spent or reserved; review the shortfall.",
                payload={
                    "payment_id": payment.payment_id,
                    "attribution_id": attribution.attribution_id,
                    "requested_reversal_paise": remaining_target,
                    "reversed_paise": reversal,
                    "shortfall_paise": reversal - available,
                },
            )

    reservation = (
        db.query(GymReferralCreditReservation)
        .filter(
            GymReferralCreditReservation.payment_id == payment.payment_id,
            GymReferralCreditReservation.status.in_(("reserved", "spent")),
        )
        .with_for_update(nowait=False)
        .first()
    )
    if reservation:
        if reservation.status == "reserved":
            reservation.status = "spent"
            spend_key = f"credit-spend:{payment.payment_id}"
            exists = (
                db.query(GymReferralCreditLedger.ledger_id)
                .filter_by(idempotency_key=spend_key)
                .first()
            )
            if not exists:
                db.add(
                    GymReferralCreditLedger(
                        user_id=reservation.user_id,
                        gym_id=reservation.gym_id,
                        payment_id=payment.payment_id,
                        entry_type="spent",
                        amount_delta_paise=-reservation.amount_paise,
                        idempotency_key=spend_key,
                        is_demo=bool(reservation.is_demo),
                    )
                )
        target_restore = min(
            reservation.amount_paise,
            reservation.amount_paise * total_refunded_paise // payment_amount_paise,
        )
        restore = max(0, target_restore - reservation.restored_paise)
        if restore:
            reservation.restored_paise += restore
            restored_at = utc_now()
            expiry_days = (
                referral_credit_expiry_days(
                    db,
                    gym_id=cast(str, payment.gym_id),
                )
                if payment.gym_id
                else 90
            )
            db.add(
                GymReferralCreditLedger(
                    user_id=reservation.user_id,
                    gym_id=reservation.gym_id,
                    payment_id=payment.payment_id,
                    entry_type="spent_restored",
                    amount_delta_paise=restore,
                    idempotency_key=f"spent-restored:{refund_id}:{payment.payment_id}",
                    created_at=restored_at,
                    expires_at=restored_at + timedelta(days=expiry_days),
                    is_demo=bool(reservation.is_demo),
                )
            )


def record_razorpay_refund_event(
    *, event: dict[str, Any], db: Session, provider_event_id: str | None = None
) -> dict[str, str]:
    event_name = str(event.get("event") or "")
    refund_data = (
        (((event.get("payload") or {}).get("refund") or {}).get("entity"))
        or {}
    )
    refund_id = str(refund_data.get("id") or "")
    provider_payment_id = str(refund_data.get("payment_id") or "")
    if not refund_id or not provider_payment_id:
        return {"status": "ignored", "reason": "missing refund or payment id"}

    status_by_event = {
        "refund.created": "created",
        "refund.processed": "processed",
        "refund.failed": "failed",
    }
    new_status = status_by_event.get(event_name)
    if not new_status:
        return {"status": "ignored", "reason": "unsupported refund event"}
    try:
        amount_paise = int(refund_data.get("amount") or 0)
    except (TypeError, ValueError):
        amount_paise = 0
    currency = str(refund_data.get("currency") or "").upper()

    if db.in_transaction():
        db.commit()
    with db.begin():
        payment = (
            db.query(Payment)
            .filter(
                Payment.provider == "razorpay",
                Payment.provider_payment_id == provider_payment_id,
            )
            .with_for_update(nowait=False)
            .first()
        )
        if not payment:
            _record_reconciliation(
                db,
                event_type=event_name,
                reference=provider_payment_id,
                notes="Razorpay refund webhook received for an unknown payment.",
                payload={"provider_refund_id": refund_id, "provider_payment_id": provider_payment_id},
            )
            return {"status": "ok", "note": "reconciliation_recorded"}
        if payment.status not in {"succeeded", "refunded"}:
            _record_reconciliation(
                db,
                event_type=f"{event_name}.unexpected_payment_state",
                reference=refund_id,
                notes="Razorpay refund was reported for a payment not recorded as captured.",
                payload={"payment_id": payment.payment_id, "payment_status": payment.status},
            )
            return {"status": "ok", "note": "refund_review"}
        if amount_paise <= 0 or currency != "INR":
            _record_reconciliation(
                db,
                event_type=f"{event_name}.invalid",
                reference=refund_id,
                notes="Razorpay refund had an invalid amount or currency.",
                payload={"payment_id": payment.payment_id, "amount_paise": amount_paise, "currency": currency},
            )
            return {"status": "ok", "note": "refund_review"}

        refund = (
            db.query(PaymentRefund)
            .filter(PaymentRefund.provider_refund_id == refund_id)
            .with_for_update(nowait=False)
            .first()
        )
        if refund and refund.payment_id != payment.payment_id:
            _record_reconciliation(
                db,
                event_type=f"{event_name}.mismatch",
                reference=refund_id,
                notes="Razorpay refund id was reused for a different local payment.",
                payload={"existing_payment_id": refund.payment_id, "received_payment_id": payment.payment_id},
            )
            return {"status": "ok", "note": "refund_review"}

        previous_status = refund.status if refund else None
        if not refund:
            refund = PaymentRefund(
                provider_refund_id=refund_id,
                payment_id=payment.payment_id,
                amount_paise=amount_paise,
                currency=currency,
                status=new_status,
                provider_event_id=provider_event_id,
                processed_at=utc_now() if new_status == "processed" else None,
            )
            db.add(refund)
            db.flush()
        elif refund.status != "processed":
            refund.amount_paise = amount_paise
            refund.currency = currency
            refund.status = new_status
            refund.provider_event_id = provider_event_id or refund.provider_event_id
            if new_status == "processed":
                refund.processed_at = utc_now()

        if new_status != "processed" or previous_status == "processed" or refund.status != "processed":
            return {"status": "ok", "note": "refund_recorded"}

        already_refunded = (
            db.query(func.coalesce(func.sum(PaymentRefund.amount_paise), 0))
            .filter(
                PaymentRefund.payment_id == payment.payment_id,
                PaymentRefund.status == "processed",
                PaymentRefund.refund_id != refund.refund_id,
            )
            .scalar()
        )
        total_refunded_paise = int(already_refunded or 0) + refund.amount_paise
        payment_amount_paise = int(Decimal(cast(Decimal, payment.amount)) * 100)
        if total_refunded_paise > payment_amount_paise:
            refund.status = "review"
            _record_reconciliation(
                db,
                event_type="refund.amount_exceeds_payment",
                reference=refund_id,
                notes="Processed Razorpay refunds exceed the original payment amount.",
                payload={
                    "payment_id": payment.payment_id,
                    "total_refunded_paise": total_refunded_paise,
                    "payment_amount_paise": payment_amount_paise,
                },
            )
            return {"status": "ok", "note": "refund_review"}

        if total_refunded_paise >= payment_amount_paise:
            setattr(payment, "status", "refunded")
            db.query(GymMembership).filter(
                GymMembership.payment_id == payment.payment_id,
                GymMembership.status == "active",
            ).update({"status": "cancelled"}, synchronize_session="fetch")
        _apply_refund_credit_adjustments(
            db,
            payment=payment,
            total_refunded_paise=total_refunded_paise,
            refund_id=refund_id,
        )
    return {"status": "ok", "note": "refund_processed"}
