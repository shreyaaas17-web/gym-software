# app/api/v1/payments.py
from typing import Any, Optional, cast
from fastapi import APIRouter, Depends, Request, Header, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from datetime import datetime, timedelta
from decimal import Decimal
import logging
import traceback
from uuid import uuid4

from app.core.database import get_db
from app.models.users import User
from app.models import Subscription, SubscriptionTier, Payment, Invoice, PaymentReconciliationEvent
from app.models.member_profiles import MemberProfile
from app.core.dependencies import get_current_user
from app.core.security import validate_callback
from app.services.audit_log_service import write_audit_log
from app.services.paystack_service import PaystackService
from app.services.razorpay_service import RazorpayService
from app.core.time import utc_now
from app.schemas.invoices import InvoiceOut
from app.services.member_onboarding import member_onboarding_status
from app.services.gym_checkout import (
    activate_gym_membership,
    finalize_offer_payment,
    is_gym_payment,
)
from app.services.gym_events import confirm_event_registration, is_event_ticket_payment
from app.services.gym_referrals import record_razorpay_refund_event, finalize_referral_payment

router = APIRouter(tags=["Payments"])
razorpay_service = RazorpayService()
paystack_service = PaystackService()
logger = logging.getLogger(__name__)


# -----------------------
# Helper: find user's active or pending subscription
# -----------------------
def _get_user_active_or_pending(db: Session, user_id: str):
    return (
        db.query(Subscription)
        .filter(
            Subscription.user_id == user_id,
            Subscription.status.in_(["active", "pending"])
        )
        .order_by(Subscription.created_at.desc())
        .first()
    )


def _issue_invoice(
    db: Session,
    payment: Payment,
    subscription: Subscription | None = None,
    currency: str = "GHS",
) -> Invoice | None:
    if payment.payment_type != "subscription" or not payment.subscription_id:
        return None

    existing = db.query(Invoice).filter(Invoice.payment_id == payment.payment_id).first()
    if existing:
        return existing

    subscription = subscription or payment.subscription
    user = payment.user
    if not subscription or not user:
        raise HTTPException(status_code=409, detail="Cannot issue invoice for incomplete payment records")

    issued_at = payment.succeeded_at or utc_now()
    invoice = Invoice(
        invoice_number=f"IMP-{issued_at:%Y%m%d}-{uuid4().hex[:12].upper()}",
        user_id=payment.user_id,
        payment_id=payment.payment_id,
        billed_to_name=user.full_name,
        billed_to_email=user.email,
        description=f"Subscription plan: {subscription.plan_name}"[:255],
        amount=Decimal(payment.amount),
        currency=currency.upper(),
        issued_at=issued_at,
        is_demo=bool(getattr(payment, "is_demo", False)),
    )
    db.add(invoice)
    return invoice


def _require_onboarded_member(db: Session, user: User) -> None:
    profile = db.get(MemberProfile, user.user_id)
    if not member_onboarding_status(profile)["complete"]:
        raise HTTPException(
            status_code=409,
            detail="Complete member onboarding before buying a membership.",
        )


def _razorpay_checkout_payload(order: dict, payment: Payment) -> dict:
    return {
        "provider": "razorpay",
        "key_id": razorpay_service.key_id,
        "order_id": order["id"],
        "amount": int(order["amount"]),
        "currency": "INR",
        "reference": payment.payment_id,
    }


def _initialize_razorpay_order(
    payment: Payment, subscription: Subscription, user: User, db: Session
) -> dict:
    stored_payment = (
        db.query(Payment)
        .filter(Payment.payment_id == payment.payment_id)
        .with_for_update(nowait=False)
        .first()
    )
    if not stored_payment:
        raise HTTPException(status_code=404, detail="Payment not found.")
    metadata = dict(stored_payment.payment_metadata or {})
    order_id = metadata.get("razorpay_order_id")
    if order_id:
        order = {
            "id": order_id,
            "amount": int(Decimal(payment.amount) * 100),
            "currency": "INR",
        }
    else:
        order = razorpay_service.create_order(
            amount=Decimal(payment.amount),
            receipt=payment.payment_id,
            notes={
                "user_id": str(user.user_id),
                "subscription_id": str(subscription.subscription_id),
            },
        )
        metadata["razorpay_order_id"] = order["id"]
        stored_payment.payment_metadata = metadata
        db.add(stored_payment)
        db.commit()
        payment.payment_metadata = metadata
    return _razorpay_checkout_payload(order, payment)


# -------------------------------------------------
# INITIALIZE SUBSCRIPTION PAYMENT (idempotent-ish)
# -------------------------------------------------
@router.post("/initialize")
def initialize_subscription_payment(
    request: Request,
    tier_id: str,
    callback_url: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role != "gym_user":
        raise HTTPException(status_code=403, detail="Only gym users can have subscriptions")

    _require_onboarded_member(db, current_user)

    tier = db.query(SubscriptionTier).filter(
        SubscriptionTier.tier_id == tier_id,
        SubscriptionTier.is_active == True
    ).first()

    if not tier:
        raise HTTPException(status_code=404, detail="Subscription tier not found")

    # Only allow user tier subscriptions for gym users (business rule)
    if tier.tier_type != "user":
        raise HTTPException(status_code=403, detail="Tier not available for user subscriptions")

    validate_callback(callback_url)

    # Check for existing active / pending subscription (idempotency)
    existing = _get_user_active_or_pending(db, current_user.user_id)
    if existing:
        # If already active
        if existing.status == "active":
            # If already on same tier, return existing state
            if str(existing.tier_id) == str(tier.tier_id):
                return {
                    "status": "already_active",
                    "subscription_id": existing.subscription_id,
                    "tier_id": existing.tier_id,
                }
            # Different tier while active: require explicit upgrade endpoint
            raise HTTPException(
                status_code=400,
                detail="Active subscription exists. Use upgrade endpoint to change tiers."
            )
        # If pending: return reference or attempt to re-init if necessary
        if existing.status == "pending":
            pending_payment = None
            # try to find the most recent pending payment
            for p in (existing.payments or []):
                if p.status == "pending":
                    pending_payment = p
                    break

            if pending_payment:
                if pending_payment.provider == "razorpay":
                    try:
                        checkout = _initialize_razorpay_order(
                            pending_payment, existing, current_user, db
                        )
                        return {"status": "pending", **checkout}
                    except HTTPException as error:
                        logger.info(
                            "Razorpay order initialization failed for payment %s: %s",
                            pending_payment.payment_id,
                            error.detail,
                        )
                        raise HTTPException(
                            status_code=502,
                            detail="Payment provider initialization failed; "
                            f"reference={pending_payment.payment_id}",
                        ) from error

                legacy_init = (pending_payment.payment_metadata or {}).get("init") or {}
                return {
                    "status": "pending",
                    "reference": pending_payment.payment_id,
                    "authorization_url": legacy_init.get("authorization_url"),
                    "note": "Legacy Paystack payment retained for reconciliation.",
                }
            # No pending payment (unexpected)
            raise HTTPException(status_code=500, detail="Pending subscription found but no pending payment")

    # No existing active/pending: create new pending subscription + payment
    try:
        member_id = current_user.user_id
        selected_tier_id = tier.tier_id
        tier_amount = Decimal(tier.price_monthly)
        tier_name = tier.tier_name
        subscription = Subscription(
            user_id=member_id,
            tier_id=selected_tier_id,
            plan_name=tier_name,
            status="pending",
            provider="razorpay",
        )
        db.add(subscription)
        db.flush()
        subscription_id = subscription.subscription_id
        expected = int(tier_amount * 100)

        payment = Payment(
            user_id=member_id,
            subscription_id=subscription_id,
            amount=tier_amount,
            net_amount=Decimal("0.00"),
            status="pending",
            payment_type="subscription",
            provider="razorpay",
            payment_metadata={
                "expected_amount": expected,
                "currency": "INR",
                "created_at": utc_now().isoformat(),
                "init": None
            },
        )
        db.add(payment)
        db.flush()
        reference = payment.payment_id

        # commit local rows to guarantee reconciliation record exists
        db.commit()

        # Try provider initialize. If it fails, keep local pending rows but record init error.
        try:
            checkout = _initialize_razorpay_order(payment, subscription, current_user, db)

            # Audit: record initialization for investigation (not a success charge yet)
            write_audit_log(
                db,
                category="money",
                action="payment.initialized",
                entity_type="payment",
                entity_id=reference,
                actor=current_user,
                request=request,
                success=True,
                amount=tier_amount,
                currency="INR",
                provider="razorpay",
                provider_reference=reference,
                payer_user_id=member_id,
                metadata={
                    "source": "initialize",
                    "status": "initialized",
                    "tier_id": tier_id,
                    "subscription_id": subscription_id,
                    "payee": "platform",
                },
            )
            db.commit()

            return checkout

        except HTTPException as he:
            # provider initialization failure - keep pending rows but record the failure so support can reconcile
            try:
                with db.begin():
                    p = db.query(Payment).filter(Payment.payment_id == reference).with_for_update().first()
                    pm = p.payment_metadata or {}
                    pm["init_error"] = {
                        "error": str(he.detail if hasattr(he, "detail") else he),
                        "at": utc_now().isoformat(),
                    }
                    p.payment_metadata = pm
                    db.add(p)
            except Exception:
                logger.exception("Failed to persist init error metadata for payment %s", reference)

            # Return error, but client has the reference to retry/verify later
            raise HTTPException(status_code=502, detail=f"Payment provider initialization failed; reference={reference}")

    except IntegrityError:
        db.rollback()
        # Race: another request created the pending/active row. Fetch it and return an idempotent response.
        existing = _get_user_active_or_pending(db, current_user.user_id)
        if not existing:
            raise HTTPException(status_code=500, detail="Integrity error during initialization")

        if existing.status == "active":
            if str(existing.tier_id) == str(tier.tier_id):
                return {"status": "already_active", "subscription_id": existing.subscription_id, "tier_id": existing.tier_id}
            raise HTTPException(status_code=400, detail="Active subscription exists. Use upgrade endpoint.")

        # pending
        pending_payment = next((p for p in (existing.payments or []) if p.status == "pending"), None)
        if pending_payment:
            if pending_payment.provider == "razorpay":
                checkout = _initialize_razorpay_order(
                    pending_payment, existing, current_user, db
                )
                return {"status": "pending", **checkout}
            pm = pending_payment.payment_metadata or {}
            init_info = pm.get("init") or {}
            return {
                "status": "pending",
                "reference": pending_payment.payment_id,
                "authorization_url": init_info.get("authorization_url"),
                "note": "race: returning existing pending"
            }
        raise HTTPException(status_code=500, detail="Race: pending subscription exists but no pending payment")
    except HTTPException:
        # re-raise known fastapi HTTP exceptions
        db.rollback()
        raise
    except Exception:
        db.rollback()
        logger.exception("Failed to initialize subscription payment")
        raise HTTPException(status_code=500, detail="Failed to initialize payment")







# -------------------------------------------------
# VERIFY PAYMENT (MANUAL / POLLING)
# -------------------------------------------------
@router.post("/verify/{reference}")
async def verify_payment(
    reference: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    client_error: Optional[HTTPException] = None

    try:
        # Lock the payment row (this will use the session transaction implicitly)
        payment = (
            db.query(Payment)
            .filter(Payment.payment_id == reference)
            .with_for_update(nowait=False)
            .first()
        )

        if not payment:
            raise HTTPException(status_code=404, detail="Payment not found")

        if payment.user_id != current_user.user_id:
            raise HTTPException(status_code=403, detail="Not allowed")

        if is_gym_payment(payment):
            raise HTTPException(status_code=400, detail="Verify gym payments through the gym checkout.")

        # Idempotent fast path
        if payment.status == "succeeded":
            invoice = _issue_invoice(
                db,
                payment,
                currency=str((payment.payment_metadata or {}).get("currency") or "GHS"),
            )
            if invoice:
                db.commit()
            return {"status": "succeeded", "invoice_id": invoice.invoice_id if invoice else None}

        if payment.payment_type == "subscription":
            _require_onboarded_member(db, current_user)

        if payment.provider == "razorpay":
            try:
                checkout_response = await request.json()
            except Exception as error:
                raise HTTPException(status_code=400, detail="Invalid Razorpay payment response.") from error
            if not isinstance(checkout_response, dict):
                raise HTTPException(status_code=400, detail="Invalid Razorpay payment response.")
            order_id = str(checkout_response.get("razorpay_order_id") or "")
            provider_payment_id = str(checkout_response.get("razorpay_payment_id") or "")
            signature = str(checkout_response.get("razorpay_signature") or "")
            expected_order_id = str((payment.payment_metadata or {}).get("razorpay_order_id") or "")
            if not order_id or not provider_payment_id or not signature:
                raise HTTPException(status_code=400, detail="Razorpay payment signature is required.")
            if order_id != expected_order_id:
                raise HTTPException(status_code=400, detail="Razorpay order does not match this payment.")
            if not razorpay_service.verify_payment_signature(
                order_id=order_id,
                payment_id=provider_payment_id,
                signature=signature,
            ):
                raise HTTPException(status_code=400, detail="Invalid Razorpay payment signature.")
            verification = razorpay_service.fetch_payment(provider_payment_id)
            if str(verification.get("order_id") or "") != expected_order_id:
                raise HTTPException(status_code=400, detail="Razorpay payment is for a different order.")
            duplicate_payment = db.query(Payment).filter(
                Payment.provider == "razorpay",
                Payment.provider_payment_id == provider_payment_id,
                Payment.payment_id != payment.payment_id,
            ).first()
            if duplicate_payment:
                raise HTTPException(status_code=409, detail="Razorpay payment is already recorded.")
        elif payment.provider == "paystack":
            verification = paystack_service.verify_transaction(reference)
        else:
            raise HTTPException(status_code=409, detail="Unsupported payment provider.")
        provider_status = str(verification.get("status") or "").lower()

        # provider returns amount in smallest unit
        provider_amount = int(verification.get("amount", 0))
        provider_currency = (verification.get("currency") or "").upper()
        metadata = verification.get("metadata") or {}

        pm = payment.payment_metadata or {}
        expected_local_amount = int(Decimal(payment.amount) * 100)
        expected_currency = str(
            pm.get("currency")
            or ("INR" if payment.provider == "razorpay" else "GHS")
        ).upper()

        # Advisory: compare provided expected_amount to local expected; record warnings, don't fail on mismatch
        raw_expected_amount = pm.get("expected_amount", metadata.get("expected_amount"))
        if raw_expected_amount is not None:
            try:
                if int(raw_expected_amount) != expected_local_amount:
                    pm.setdefault("verification_warnings", []).append({
                        "reason": "expected_amount_local_mismatch",
                        "metadata_expected_amount": raw_expected_amount,
                        "local_expected_amount": expected_local_amount,
                        "at": utc_now().isoformat()
                    })
            except (TypeError, ValueError):
                pm.setdefault("verification_warnings", []).append({
                    "reason": "invalid_expected_amount",
                    "metadata_expected_amount": raw_expected_amount,
                    "at": utc_now().isoformat()
                })

        # Handle provider not-success states
        if provider_status != "success":
            payment.raw_provider_payload = verification

            if provider_status in {"failed", "abandoned", "reversed", "cancelled"}:
                payment.status = "failed"
                payment.failed_at = utc_now()
                payment.failure_code = "provider_not_success"
                pm.setdefault("verification_issues", []).append({
                    "reason": "provider_not_success",
                    "provider_status": provider_status,
                    "at": utc_now().isoformat()
                })
                client_error = HTTPException(status_code=400, detail="Provider transaction is not successful")
            else:
                pm.setdefault("verification_warnings", []).append({
                    "reason": "provider_not_success_yet",
                    "provider_status": provider_status or None,
                    "at": utc_now().isoformat()
                })

            payment.payment_metadata = pm
            db.add(payment)
            if payment.status == "failed":
                write_audit_log(
                    db,
                    category="money",
                    action="payment.failed",
                    entity_type="payment",
                    entity_id=payment.payment_id,
                    actor=current_user,
                    request=request,
                    success=False,
                    error_message=f"provider_status={provider_status}",
                    amount=Decimal(payment.amount),
                    currency=(provider_currency or expected_currency),
                    provider=payment.provider,
                    provider_reference=payment.provider_payment_id or reference,
                    payer_user_id=current_user.user_id,
                    metadata={
                        "source": "verify",
                        "failure_code": payment.failure_code,
                        "subscription_id": payment.subscription_id,
                        "payee": "platform",
                    },
                )

            # Persist failure/warning state before returning
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                raise HTTPException(status_code=400, detail="Subscription activation conflict")
            if client_error:
                raise client_error
            return {"status": payment.status}

        # Verify currency & amount (local amount is authoritative)
        if provider_currency != expected_currency or provider_amount != expected_local_amount:
            payment.status = "failed"
            payment.failed_at = utc_now()
            payment.failure_code = "amount_currency_mismatch"
            pm.setdefault("verification_issues", []).append({
                "reason": "amount_currency_mismatch",
                "provider_amount": provider_amount,
                "expected_amount": expected_local_amount,
                "at": utc_now().isoformat()
            })
            payment.payment_metadata = pm
            db.add(payment)
            write_audit_log(
                db,
                category="money",
                action="payment.failed",
                entity_type="payment",
                entity_id=payment.payment_id,
                actor=current_user,
                request=request,
                success=False,
                error_message="amount_currency_mismatch",
                amount=Decimal(payment.amount),
                currency=(provider_currency or expected_currency),
                provider=payment.provider,
                provider_reference=payment.provider_payment_id or reference,
                payer_user_id=current_user.user_id,
                metadata={
                    "source": "verify",
                    "provider_amount": provider_amount,
                    "provider_currency": provider_currency,
                    "expected_amount": expected_local_amount,
                    "subscription_id": payment.subscription_id,
                    "payee": "platform",
                },
            )
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                raise HTTPException(status_code=400, detail="Subscription activation conflict")
            raise HTTPException(status_code=400, detail="Payment amount or currency does not match expected value")

        # Guard metadata subscription/user match
        if payment.provider == "paystack" and (
            str(metadata.get("user_id")) != str(payment.user_id)
            or str(metadata.get("subscription_id")) != str(payment.subscription_id)
        ):
            payment.status = "failed"
            payment.failed_at = utc_now()
            payment.failure_code = "metadata_mismatch"
            pm.setdefault("verification_issues", []).append({
                "reason": "metadata_mismatch",
                "metadata": metadata,
                "at": utc_now().isoformat()
            })
            payment.payment_metadata = pm
            db.add(payment)
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                raise HTTPException(status_code=400, detail="Subscription activation conflict")
            raise HTTPException(status_code=400, detail="Payment metadata mismatch")

        # Passed validation; apply success
        subscription = payment.subscription
        if not subscription:
            payment.status = "failed"
            payment.failed_at = utc_now()
            payment.failure_code = "missing_subscription"
            payment.payment_metadata = pm
            db.add(payment)
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                raise HTTPException(status_code=400, detail="Subscription activation conflict")
            raise HTTPException(status_code=500, detail="Subscription missing for payment")

        # Write success fields
        payment.status = "succeeded"
        payment.provider_payment_id = str(verification.get("id"))
        provider_fees = verification.get("fees", 0) or 0
        payment.fee = Decimal(provider_fees) / 100
        payment.net_amount = Decimal(payment.amount) - payment.fee
        payment.succeeded_at = utc_now()
        payment.raw_provider_payload = verification

        # Start billing period using tier.duration_days (fallback to 30)
        now = utc_now()
        days = getattr(subscription.tier, "duration_days", 30) or 30
        subscription.current_period_start = now
        subscription.current_period_end = now + timedelta(days=int(days))
        subscription.status = "active"
        subscription.provider = payment.provider

        # Sync entitlement
        user = subscription.user
        user.current_subscription_tier_id = subscription.tier_id

        # store verification in metadata too
        pm["provider_verification"] = {
            "id": verification.get("id"),
            "raw": verification,
            "verified_at": utc_now().isoformat()
        }
        payment.payment_metadata = pm
        invoice = _issue_invoice(db, payment, subscription, provider_currency)

        db.add(payment)
        db.add(subscription)
        db.add(user)
        write_audit_log(
            db,
            category="money",
            action="payment.succeeded",
            entity_type="payment",
            entity_id=payment.payment_id,
            actor=current_user,
            request=request,
            success=True,
            amount=Decimal(payment.amount),
            currency=provider_currency or "GHS",
            provider=payment.provider,
            provider_reference=payment.provider_payment_id or reference,
            payer_user_id=current_user.user_id,
            metadata={
                "source": "verify",
                "subscription_id": payment.subscription_id,
                "payee": "platform",
            },
        )

        # Persist success atomically
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(status_code=400, detail="Subscription activation conflict")

        return {
            "status": payment.status,
            "invoice_id": invoice.invoice_id if invoice else None,
        }

    except HTTPException:
        # re-raise known HTTP exceptions
        raise
    except Exception:
        # Unexpected error: log and return 500
        logger.exception("Unhandled exception during verify for reference %s: %s", reference, traceback.format_exc())
        try:
            db.rollback()
        except Exception:
            pass
        raise HTTPException(status_code=500, detail="Internal server error while verifying payment")






# -------------------------------------------------
# WEBHOOK
# -------------------------------------------------
def handle_razorpay_payment_webhook(
    *, event: dict, db: Session, request: Request | None = None
) -> dict:
    event_name = str(event.get("event") or "")
    if event_name in {"refund.created", "refund.processed", "refund.failed"}:
        event_id = request.headers.get("x-razorpay-event-id") if request else None
        return record_razorpay_refund_event(
            event=event,
            db=db,
            provider_event_id=event_id,
        )
    if event_name not in {"payment.captured", "order.paid"}:
        return {"status": "ignored", "reason": "unsupported event"}

    data = (
        (((event.get("payload") or {}).get("payment") or {}).get("entity"))
        or {}
    )
    order_id = str(data.get("order_id") or "")
    provider_payment_id = str(data.get("id") or "")
    if not order_id or not provider_payment_id:
        return {"status": "ignored", "reason": "missing order or payment id"}

    try:
        with db.begin():
            payment = (
                db.query(Payment)
                .filter(
                    Payment.provider == "razorpay",
                    Payment.payment_metadata["razorpay_order_id"].as_string() == order_id,
                )
                .with_for_update(nowait=False)
                .first()
            )
            if not payment:
                existing = (
                    db.query(PaymentReconciliationEvent)
                    .filter(
                        PaymentReconciliationEvent.provider == "razorpay",
                        PaymentReconciliationEvent.provider_event == event_name,
                        PaymentReconciliationEvent.reference == order_id,
                    )
                    .with_for_update(nowait=False)
                    .first()
                )
                now_iso = utc_now().isoformat()
                if existing:
                    payload = existing.payload or {}
                    payload["seen_count"] = int(payload.get("seen_count", 1)) + 1
                    payload["last_seen_at"] = now_iso
                    payload["last_event"] = event
                    existing.payload = payload
                else:
                    db.add(
                        PaymentReconciliationEvent(
                            provider="razorpay",
                            provider_event=event_name,
                            provider_event_id=(request.headers.get("x-razorpay-event-id") if request else None),
                            reference=order_id,
                            status="open",
                            payload={
                                "seen_count": 1,
                                "first_seen_at": now_iso,
                                "last_seen_at": now_iso,
                                "last_event": event,
                            },
                            notes="Razorpay webhook received for an unknown order.",
                        )
                    )
                return {"status": "ok", "note": "reconciliation_recorded"}

            if payment.status in {"succeeded", "refunded"}:
                _issue_invoice(
                    db, payment,
                    currency=str((payment.payment_metadata or {}).get("currency") or "INR"),
                )
                already_processed_metadata = (
                    cast(dict[str, Any] | None, payment.payment_metadata) or {}
                )
                if (
                    is_event_ticket_payment(payment)
                    and already_processed_metadata.get("manual_refund_required")
                ):
                    return {"status": "ok", "note": "manual_refund_required"}
                return {"status": "ok", "note": "already processed"}

            amount = int(data.get("amount") or 0)
            currency = str(data.get("currency") or "").upper()
            expected_amount = int(Decimal(payment.amount) * 100)
            if (
                amount != expected_amount
                or currency != "INR"
                or str(data.get("status") or "").lower() != "captured"
            ):
                payment.status = "failed"
                payment.failed_at = utc_now()
                payment.failure_code = "amount_currency_mismatch"
                metadata = payment.payment_metadata or {}
                metadata.setdefault("webhook_issues", []).append(
                    {
                        "reason": "amount_currency_or_status_mismatch",
                        "provider_amount": amount,
                        "expected_amount": expected_amount,
                        "provider_currency": currency,
                        "provider_status": data.get("status"),
                        "at": utc_now().isoformat(),
                    }
                )
                payment.payment_metadata = metadata
                db.add(payment)
                return {"status": "ok", "note": "mismatch"}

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
                logger.error("Razorpay payment %s is already linked to another payment", provider_payment_id)
                return {"status": "ok", "note": "duplicate_payment"}

            if is_gym_payment(payment):
                payment.status = "succeeded"
                payment.provider_payment_id = provider_payment_id
                payment.fee = Decimal(data.get("fee") or 0) / 100
                payment.net_amount = Decimal(payment.amount) - payment.fee
                payment.succeeded_at = utc_now()
                payment.raw_provider_payload = data
                finalize_referral_payment(db, payment)
                finalize_offer_payment(db, payment)
                activate_gym_membership(db, payment)
                return {"status": "ok"}

            if is_event_ticket_payment(payment):
                fee = Decimal(data.get("fee") or 0) / 100
                setattr(payment, "status", "succeeded")
                setattr(payment, "provider_payment_id", provider_payment_id)
                setattr(payment, "fee", fee)
                setattr(
                    payment,
                    "net_amount",
                    Decimal(cast(Decimal, payment.amount)) - fee,
                )
                setattr(payment, "succeeded_at", utc_now())
                setattr(payment, "raw_provider_payload", data)
                registration = confirm_event_registration(db, payment)
                if registration.status != "confirmed":
                    return {"status": "ok", "note": "manual_refund_required"}
                return {"status": "ok"}

            subscription = payment.subscription
            if not subscription:
                payment.status = "failed"
                payment.failed_at = utc_now()
                payment.failure_code = "missing_subscription"
                db.add(payment)
                return {"status": "ok", "note": "missing subscription"}

            payment.status = "succeeded"
            payment.provider_payment_id = provider_payment_id
            payment.fee = Decimal(data.get("fee") or 0) / 100
            payment.net_amount = Decimal(payment.amount) - payment.fee
            payment.succeeded_at = utc_now()
            payment.raw_provider_payload = data
            metadata = payment.payment_metadata or {}
            metadata["raw_webhook"] = data
            metadata["razorpay_webhook_event_id"] = (
                request.headers.get("x-razorpay-event-id") if request else None
            )
            payment.payment_metadata = metadata

            now = utc_now()
            days = getattr(subscription.tier, "duration_days", 30) or 30
            subscription.current_period_start = now
            subscription.current_period_end = now + timedelta(days=int(days))
            subscription.status = "active"
            subscription.provider = "razorpay"
            user = subscription.user
            user.current_subscription_tier_id = subscription.tier_id
            _issue_invoice(db, payment, subscription, "INR")
            db.add_all([payment, subscription, user])
            write_audit_log(
                db,
                category="money",
                action="payment.succeeded",
                entity_type="payment",
                entity_id=payment.payment_id,
                actor=None,
                request=request,
                success=True,
                amount=Decimal(payment.amount),
                currency="INR",
                provider="razorpay",
                provider_reference=provider_payment_id,
                payer_user_id=payment.user_id,
                metadata={"source": "webhook", "event": event_name, "subscription_id": payment.subscription_id},
            )
        return {"status": "ok"}
    except IntegrityError as error:
        db.rollback()
        logger.exception("Razorpay webhook integrity error for order %s", order_id)
        raise HTTPException(status_code=500, detail="Integrity error processing webhook") from error
    except Exception as error:
        db.rollback()
        logger.exception("Razorpay webhook failed for order %s", order_id)
        raise HTTPException(status_code=500, detail="Internal error processing webhook") from error


def handle_paystack_payment_webhook(*, event: dict, db: Session, request: Request | None = None) -> dict:
    """
    Legacy handler for Paystack payment webhooks received by the unified webhook.

    Expects `event` to already be parsed JSON, and signature verification to be handled by the caller.
    """
    event_name = str(event.get("event") or "")

    # Refund events: record for manual reconciliation (no automated refunds flow yet).
    if event_name.startswith("refund."):
        data = event.get("data", {}) or {}
        # Prefer original transaction reference (Paystack refund fetch uses it).
        reference = str(data.get("transaction_reference") or data.get("reference") or "").strip()
        if not reference:
            reference = str(data.get("id") or "unknown")

        now_iso = utc_now().isoformat()
        try:
            with db.begin():
                existing = db.query(PaymentReconciliationEvent).filter(
                    PaymentReconciliationEvent.provider == "paystack",
                    PaymentReconciliationEvent.provider_event == event_name,
                    PaymentReconciliationEvent.reference == reference,
                ).with_for_update(nowait=False).first()

                if existing:
                    payload = existing.payload or {}
                    payload["seen_count"] = int(payload.get("seen_count", 1)) + 1
                    payload["last_seen_at"] = now_iso
                    payload["last_event"] = event
                    existing.payload = payload
                    db.add(existing)
                    reconciliation_event_id = existing.reconciliation_event_id
                else:
                    recon = PaymentReconciliationEvent(
                        provider="paystack",
                        provider_event=event_name,
                        provider_event_id=str(data.get("id")) if data.get("id") is not None else None,
                        reference=reference,
                        status="open",
                        payload={
                            "seen_count": 1,
                            "first_seen_at": now_iso,
                            "last_seen_at": now_iso,
                            "last_event": event,
                        },
                        notes="Refund webhook recorded for manual reconciliation",
                    )
                    db.add(recon)
                    db.flush()
                    reconciliation_event_id = recon.reconciliation_event_id

                write_audit_log(
                    db,
                    category="money",
                    action="refund.webhook_recorded",
                    entity_type="payment_reconciliation_event",
                    entity_id=reconciliation_event_id,
                    actor=None,
                    request=request,
                    success=True,
                    provider="paystack",
                    provider_reference=reference,
                    metadata={"event": event_name},
                )

        except Exception:
            logger.exception("Failed to record refund webhook reconciliation event")

        return {"status": "ok", "note": "refund_reconciliation_recorded"}

    # Only process charge.success for now (idempotent)
    if event_name == "charge.success":
        data = event.get("data", {})
        reference = data.get("reference")
        if not reference:
            return {"status": "ignored", "reason": "no reference"}

        try:
            with db.begin():
                payment = db.query(Payment).filter(
                    Payment.payment_id == reference
                ).with_for_update(nowait=False).first()

                # If local payment row does not exist, persist a reconciliation event for follow-up.
                if not payment:
                    now_iso = utc_now().isoformat()
                    provider_event = event_name or "unknown"
                    provider_event_id = str(data.get("id")) if data.get("id") is not None else None

                    existing_recon = db.query(PaymentReconciliationEvent).filter(
                        PaymentReconciliationEvent.provider == "paystack",
                        PaymentReconciliationEvent.provider_event == provider_event,
                        PaymentReconciliationEvent.reference == reference,
                    ).with_for_update(nowait=False).first()

                    if existing_recon:
                        payload = existing_recon.payload or {}
                        payload["seen_count"] = int(payload.get("seen_count", 1)) + 1
                        payload["last_seen_at"] = now_iso
                        payload["last_event"] = event
                        existing_recon.provider_event_id = provider_event_id or existing_recon.provider_event_id
                        existing_recon.payload = payload
                        db.add(existing_recon)
                        reconciliation_event_id = existing_recon.reconciliation_event_id
                    else:
                        recon = PaymentReconciliationEvent(
                            provider="paystack",
                            provider_event=provider_event,
                            provider_event_id=provider_event_id,
                            reference=reference,
                            status="open",
                            payload={
                                "seen_count": 1,
                                "first_seen_at": now_iso,
                                "last_seen_at": now_iso,
                                "last_event": event,
                            },
                            notes="Webhook received for unknown payment reference",
                        )
                        db.add(recon)
                        db.flush()
                        reconciliation_event_id = recon.reconciliation_event_id

                    logger.error(
                        "Webhook unknown payment reference %s; reconciliation event %s recorded",
                        reference,
                        reconciliation_event_id,
                    )
                    return {
                        "status": "ok",
                        "note": "reconciliation_recorded",
                        "reconciliation_event_id": reconciliation_event_id,
                    }

                # Idempotent: already processed
                if payment.status == "succeeded":
                    _issue_invoice(
                        db,
                        payment,
                        currency=str((payment.payment_metadata or {}).get("currency") or "GHS"),
                    )
                    return {"status": "ok", "note": "already processed"}

                # Validate provider payload vs local expected values (amount/currency/metadata)
                provider_amount = int(data.get("amount", 0))
                provider_currency = (data.get("currency") or "").upper()
                metadata = data.get("metadata") or {}

                if provider_currency != "GHS" or provider_amount != int(Decimal(payment.amount) * 100):
                    # mismatch: mark failed and persist reason
                    payment.status = "failed"
                    payment.failed_at = utc_now()
                    payment.failure_code = "amount_currency_mismatch"
                    pm = payment.payment_metadata or {}
                    pm.setdefault("webhook_issues", []).append({
                        "reason": "amount_currency_mismatch",
                        "provider_amount": provider_amount,
                        "expected_amount": int(Decimal(payment.amount) * 100),
                        "metadata":metadata,
                        "at": utc_now().isoformat()
                    })
                    payment.payment_metadata = pm
                    db.add(payment)
                    write_audit_log(
                        db,
                        category="money",
                        action="payment.failed",
                        entity_type="payment",
                        entity_id=payment.payment_id,
                        actor=None,
                        request=request,
                        success=False,
                        error_message="amount_currency_mismatch",
                        amount=Decimal(payment.amount),
                        currency=(provider_currency or "GHS"),
                        provider=payment.provider,
                        provider_reference=payment.provider_payment_id or reference,
                        payer_user_id=payment.user_id,
                        metadata={
                            "source": "webhook",
                            "event": "charge.success",
                            "provider_amount": provider_amount,
                            "expected_amount": int(Decimal(payment.amount) * 100),
                            "subscription_id": payment.subscription_id,
                            "payee": "platform",
                        },
                    )
                    logger.error("Webhook mismatch for %s: provider_amount=%s expected=%s",
                                 reference, provider_amount, int(Decimal(payment.amount) * 100))
                    return {"status": "ok", "note": "mismatch"}

                # Guard metadata subscription/user match (same enforcement as verify endpoint)
                if str(metadata.get("user_id")) != str(payment.user_id) or str(metadata.get("subscription_id")) != str(payment.subscription_id):
                    payment.status = "failed"
                    payment.failed_at = utc_now()
                    payment.failure_code = "metadata_mismatch"
                    pm = payment.payment_metadata or {}
                    pm.setdefault("webhook_issues", []).append({
                        "reason": "metadata_mismatch",
                        "metadata": metadata,
                        "at": utc_now().isoformat()
                    })
                    payment.payment_metadata = pm
                    db.add(payment)
                    write_audit_log(
                        db,
                        category="money",
                        action="payment.failed",
                        entity_type="payment",
                        entity_id=payment.payment_id,
                        actor=None,
                        request=request,
                        success=False,
                        error_message="metadata_mismatch",
                        amount=Decimal(payment.amount),
                        currency=(provider_currency or "GHS"),
                        provider=payment.provider,
                        provider_reference=payment.provider_payment_id or reference,
                        payer_user_id=payment.user_id,
                        metadata={
                            "source": "webhook",
                            "event": "charge.success",
                            "subscription_id": payment.subscription_id,
                            "payee": "platform",
                        },
                    )
                    logger.error("Webhook metadata mismatch for %s: metadata=%s", reference, metadata)
                    return {"status": "ok", "note": "metadata_mismatch"}

                # All good: mark succeeded
                subscription = payment.subscription
                if not subscription:
                    payment.status = "failed"
                    payment.failed_at = utc_now()
                    payment.failure_code = "missing_subscription"
                    db.add(payment)
                    write_audit_log(
                        db,
                        category="money",
                        action="payment.failed",
                        entity_type="payment",
                        entity_id=payment.payment_id,
                        actor=None,
                        request=request,
                        success=False,
                        error_message="missing_subscription",
                        amount=Decimal(payment.amount),
                        currency=(provider_currency or "GHS"),
                        provider=payment.provider,
                        provider_reference=payment.provider_payment_id or reference,
                        payer_user_id=payment.user_id,
                        metadata={
                            "source": "webhook",
                            "event": "charge.success",
                            "payee": "platform",
                        },
                    )
                    logger.error("Webhook: subscription missing for payment %s", reference)
                    return {"status": "ok", "note": "missing subscription"}

                payment.status = "succeeded"
                payment.provider_payment_id = str(data.get("id"))
                payment.fee = Decimal(data.get("fees", 0)) / 100
                payment.net_amount = Decimal(payment.amount) - payment.fee
                payment.succeeded_at = utc_now()
                payment.raw_provider_payload = data

                now = utc_now()
                days = getattr(subscription.tier, "duration_days", 30) or 30
                subscription.current_period_start = now
                subscription.current_period_end = now + timedelta(days=int(days))
                subscription.status = "active"

                user = subscription.user
                user.current_subscription_tier_id = subscription.tier_id

                # persist raw webhook for audit in metadata as well
                pm = payment.payment_metadata or {}
                pm["raw_webhook"] = data
                payment.payment_metadata = pm
                _issue_invoice(db, payment, subscription, provider_currency)

                db.add(payment)
                db.add(subscription)
                db.add(user)
                write_audit_log(
                    db,
                    category="money",
                    action="payment.succeeded",
                    entity_type="payment",
                    entity_id=payment.payment_id,
                    actor=None,
                    request=request,
                    success=True,
                    amount=Decimal(payment.amount),
                    currency=(provider_currency or "GHS"),
                    provider=payment.provider,
                    provider_reference=payment.provider_payment_id or reference,
                    payer_user_id=payment.user_id,
                    metadata={
                        "source": "webhook",
                        "subscription_id": payment.subscription_id,
                        "payee": "platform",
                        "event": "charge.success",
                    },
                )

        except IntegrityError:
            db.rollback()
            logger.exception("Webhook integrity error for reference %s", reference)
            # Return non-2xx so provider retries and we do not lose recoverable events.
            raise HTTPException(status_code=500, detail="Integrity error processing webhook")

        except Exception:
            db.rollback()
            logger.exception("Unhandled exception processing webhook for reference %s: %s", reference, traceback.format_exc())
            # Let the provider retry for transient errors
            raise HTTPException(status_code=500, detail="Internal error processing webhook")

    return {"status": "ok"}


def _require_member(current_user: User) -> None:
    if current_user.role != "gym_user":
        raise HTTPException(status_code=403, detail="Member invoices are available to members only")


@router.get("/invoices", response_model=list[InvoiceOut])
def list_my_invoices(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_member(current_user)
    return (
        db.query(Invoice)
        .filter(Invoice.user_id == current_user.user_id)
        .order_by(Invoice.issued_at.desc())
        .limit(limit)
        .offset(offset)
        .all()
    )


@router.get("/invoices/{invoice_id}", response_model=InvoiceOut)
def get_my_invoice(
    invoice_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_member(current_user)
    invoice = (
        db.query(Invoice)
        .filter(
            Invoice.invoice_id == invoice_id,
            Invoice.user_id == current_user.user_id,
        )
        .first()
    )
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return invoice


@router.post("/webhook")
async def razorpay_webhook(
    request: Request,
    x_razorpay_signature: str = Header(...),
    db: Session = Depends(get_db),
):
    raw_body = await request.body()

    if not razorpay_service.verify_webhook_signature(raw_body, x_razorpay_signature):
        raise HTTPException(status_code=400, detail="Invalid signature")

    event = await request.json()
    return handle_razorpay_payment_webhook(event=event, db=db, request=request)

