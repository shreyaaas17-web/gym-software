from datetime import datetime
from decimal import Decimal
from typing import Any, cast
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import update
from sqlalchemy.engine import CursorResult
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, get_db
from app.core.time import utc_now
from app.models.events import GymEvent, GymEventRegistration
from app.models.financials import Payment
from app.models.gyms import Gym
from app.models.relationships import GymStaff
from app.models.users import User
from app.services.gym_events import (
    EVENT_TICKET_KIND,
    RESERVATION_DURATION,
    confirm_event_registration,
)
from app.services.razorpay_service import RazorpayService

router = APIRouter(tags=["Events"])
razorpay_service = RazorpayService()


class EventCreate(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=3000)
    starts_at: datetime
    ticket_capacity: int = Field(ge=1, le=100000)
    ticket_price: Decimal = Field(default=Decimal("0"), ge=0, max_digits=10, decimal_places=2)


class PaymentVerify(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str


def _role(user: User) -> str:
    return str(getattr(user.role, "value", user.role))


def _event_payload(event: GymEvent) -> dict[str, Any]:
    return {
        "event_id": event.event_id,
        "gym_id": event.gym_id,
        "title": event.title,
        "description": event.description,
        "starts_at": event.starts_at,
        "ticket_capacity": event.ticket_capacity,
        "tickets_claimed": event.tickets_claimed,
        "tickets_remaining": max(
            0, cast(int, event.ticket_capacity) - cast(int, event.tickets_claimed)
        ),
        "ticket_price": float(cast(Decimal, event.ticket_price)),
        "currency": "INR",
        "status": event.status,
    }


def _registration_payload(registration: GymEventRegistration) -> dict[str, Any]:
    result: dict[str, Any] = {
        "registration_id": registration.registration_id,
        "event_id": registration.event_id,
        "status": registration.status,
        "checked_in_at": registration.checked_in_at,
    }
    if registration.payment_id:
        payment = registration.payment
        if payment:
            metadata = cast(dict[str, Any] | None, payment.payment_metadata) or {}
            if payment.status == "pending":
                result["checkout"] = _checkout_payload(payment)
            if payment.status == "succeeded" and metadata.get("manual_refund_required"):
                result["payment_status"] = payment.status
                result["manual_refund_required"] = True
    return result


def _checkout_payload(payment: Payment) -> dict[str, Any]:
    metadata = cast(dict[str, Any] | None, payment.payment_metadata) or {}
    return {
        "provider": "razorpay",
        "key_id": razorpay_service.key_id,
        "order_id": metadata["razorpay_order_id"],
        "amount": int(Decimal(cast(Decimal, payment.amount)) * 100),
        "currency": "INR",
        "reference": metadata["registration_id"],
    }


@router.post("/owner/gyms/{gym_id}", status_code=201)
def create_event(
    gym_id: str,
    body: EventCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    gym = db.query(Gym).filter(Gym.gym_id == gym_id).first()
    if not gym:
        raise HTTPException(status_code=404, detail="Gym not found")
    if _role(user) != "gym_owner" or gym.owner_id != user.user_id:
        raise HTTPException(status_code=403, detail="Not authorized to create events for this gym")
    if gym.status != "active":
        raise HTTPException(status_code=409, detail="Events require an active gym")
    if body.starts_at <= utc_now():
        raise HTTPException(status_code=422, detail="Event start must be in the future")
    event = GymEvent(
        gym_id=gym_id,
        title=body.title.strip(),
        description=body.description.strip() if body.description else None,
        starts_at=body.starts_at,
        ticket_capacity=body.ticket_capacity,
        ticket_price=body.ticket_price,
        is_demo=bool(gym.is_demo),
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return _event_payload(event)


@router.get("")
def list_events(
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(GymEvent, Gym.name)
        .join(Gym, Gym.gym_id == GymEvent.gym_id)
        .filter(
            GymEvent.status == "published",
            Gym.status == "active",
            GymEvent.starts_at > utc_now(),
        )
        .order_by(GymEvent.starts_at)
        .limit(limit)
        .all()
    )
    return [{**_event_payload(event), "gym_name": gym_name} for event, gym_name in rows]


@router.get("/mine")
def my_registrations(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rows = (
        db.query(GymEventRegistration, GymEvent.title)
        .join(GymEvent, GymEvent.event_id == GymEventRegistration.event_id)
        .filter(GymEventRegistration.user_id == user.user_id)
        .order_by(GymEvent.starts_at.desc())
        .all()
    )
    return [
        {**_registration_payload(registration), "event_title": title}
        for registration, title in rows
    ]


@router.post("/{event_id}/registrations", status_code=201)
def register_for_event(
    event_id: str,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if _role(user) != "gym_user":
        raise HTTPException(status_code=403, detail="Only members can register for events")
    event = (
        db.query(GymEvent)
        .filter(GymEvent.event_id == event_id)
        .with_for_update(nowait=False)
        .first()
    )
    if not event or event.status != "published":
        raise HTTPException(status_code=404, detail="Event is not available")
    if event.starts_at <= utc_now():
        raise HTTPException(status_code=409, detail="Event registration has closed")
    existing = (
        db.query(GymEventRegistration)
        .filter(
            GymEventRegistration.event_id == event_id,
            GymEventRegistration.user_id == user.user_id,
        )
        .first()
    )
    if existing:
        if existing.status == "confirmed":
            response.status_code = 200
            return _registration_payload(existing)
        payment = db.get(Payment, existing.payment_id) if existing.payment_id else None
        if payment and payment.status == "pending":
            metadata = cast(dict[str, Any] | None, payment.payment_metadata) or {}
            if metadata.get("razorpay_order_id"):
                response.status_code = 200
                return _registration_payload(existing)
        raise HTTPException(status_code=409, detail="An event registration already exists")

    claim = db.execute(
        update(GymEvent)
        .where(
            GymEvent.event_id == event_id,
            GymEvent.status == "published",
            GymEvent.tickets_claimed < GymEvent.ticket_capacity,
        )
        .values(tickets_claimed=GymEvent.tickets_claimed + 1)
        .execution_options(synchronize_session=False)
    )
    if cast(CursorResult[Any], claim).rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="All event tickets have been claimed")

    registration = GymEventRegistration(
        registration_id=str(uuid4()),
        event_id=event_id,
        user_id=cast(str, user.user_id),
        status="confirmed" if event.ticket_price == 0 else "reserved",
        reserved_until=(
            utc_now() + RESERVATION_DURATION if event.ticket_price > 0 else None
        ),
        is_demo=bool(event.is_demo),
    )
    if event.ticket_price == 0:
        db.add(registration)
        try:
            db.commit()
        except IntegrityError as error:
            db.rollback()
            raise HTTPException(status_code=409, detail="Event registration already exists") from error
        db.refresh(registration)
        return _registration_payload(registration)

    amount = Decimal(cast(Decimal, event.ticket_price))
    payment = Payment(
        payment_id=str(uuid4()),
        user_id=cast(str, user.user_id),
        gym_id=event.gym_id,
        amount=amount,
        fee=Decimal("0"),
        net_amount=amount,
        status="pending",
        payment_type="other",
        provider="razorpay",
        payment_metadata={
            "kind": EVENT_TICKET_KIND,
            "event_id": event.event_id,
            "event_title": event.title,
            "registration_id": registration.registration_id,
            "currency": "INR",
        },
        is_demo=bool(event.is_demo),
    )
    registration.payment_id = payment.payment_id
    db.add_all([payment, registration])
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="Event registration already exists") from error

    try:
        order = razorpay_service.create_order(
            amount=amount,
            receipt=cast(str, payment.payment_id),
            notes={
                "event_id": event.event_id,
                "registration_id": registration.registration_id,
                "user_id": cast(str, user.user_id),
            },
        )
    except HTTPException:
        persisted_event = db.get(GymEvent, event_id)
        persisted_registration = db.get(GymEventRegistration, registration.registration_id)
        persisted_payment = db.get(Payment, payment.payment_id)
        if not persisted_event or not persisted_registration or not persisted_payment:
            raise HTTPException(status_code=500, detail="Event ticket reservation was lost")
        db.execute(
            update(GymEvent)
            .where(
                GymEvent.event_id == event_id,
                GymEvent.tickets_claimed > 0,
            )
            .values(tickets_claimed=GymEvent.tickets_claimed - 1)
            .execution_options(synchronize_session=False)
        )
        db.delete(persisted_registration)
        setattr(persisted_payment, "status", "failed")
        setattr(persisted_payment, "failed_at", utc_now())
        setattr(persisted_payment, "failure_code", "razorpay_order_creation_failed")
        db.commit()
        raise

    persisted_payment = db.get(Payment, payment.payment_id)
    if not persisted_payment:
        raise HTTPException(status_code=500, detail="Event payment record was lost")
    metadata = dict(cast(dict[str, Any] | None, persisted_payment.payment_metadata) or {})
    metadata["razorpay_order_id"] = order["id"]
    setattr(persisted_payment, "payment_metadata", metadata)
    db.commit()
    db.refresh(registration)
    return _registration_payload(registration)


@router.post("/registrations/{registration_id}/verify")
def verify_event_registration(
    registration_id: str,
    body: PaymentVerify,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    registration = (
        db.query(GymEventRegistration)
        .filter(GymEventRegistration.registration_id == registration_id)
        .with_for_update(nowait=False)
        .first()
    )
    if not registration or registration.user_id != user.user_id:
        raise HTTPException(status_code=404, detail="Event registration not found")
    if registration.status == "confirmed":
        return _registration_payload(registration)
    payment = db.query(Payment).filter(Payment.payment_id == registration.payment_id).with_for_update().first()
    if not payment:
        raise HTTPException(status_code=409, detail="Event payment is not pending")
    metadata = cast(dict[str, Any] | None, payment.payment_metadata) or {}
    if payment.status == "succeeded" and metadata.get("manual_refund_required"):
        return _registration_payload(registration)
    if payment.status != "pending":
        raise HTTPException(status_code=409, detail="Event payment is not pending")
    order_id = str(metadata.get("razorpay_order_id") or "")
    if (
        body.razorpay_order_id != order_id
        or not razorpay_service.verify_payment_signature(
            order_id=order_id,
            payment_id=body.razorpay_payment_id,
            signature=body.razorpay_signature,
        )
    ):
        raise HTTPException(status_code=400, detail="Invalid Razorpay payment signature")
    remote = razorpay_service.fetch_payment(body.razorpay_payment_id)
    if (
        remote.get("order_id") != order_id
        or remote.get("id") != body.razorpay_payment_id
        or remote.get("amount") != int(Decimal(cast(Decimal, payment.amount)) * 100)
        or str(remote.get("currency", "")).upper() != "INR"
    ):
        raise HTTPException(status_code=400, detail="Razorpay payment does not match this ticket")
    if remote.get("status") != "success":
        return {"status": "pending"}
    duplicate = (
        db.query(Payment.payment_id)
        .filter(
            Payment.provider == "razorpay",
            Payment.provider_payment_id == body.razorpay_payment_id,
            Payment.payment_id != payment.payment_id,
        )
        .first()
    )
    if duplicate:
        raise HTTPException(status_code=409, detail="Razorpay payment is already recorded")
    setattr(payment, "status", "succeeded")
    setattr(payment, "provider_payment_id", body.razorpay_payment_id)
    fee = Decimal(remote.get("fees") or 0) / 100
    setattr(payment, "fee", fee)
    setattr(payment, "net_amount", Decimal(cast(Decimal, payment.amount)) - fee)
    setattr(payment, "succeeded_at", utc_now())
    confirm_event_registration(db, payment)
    db.commit()
    db.refresh(registration)
    return _registration_payload(registration)


@router.get("/owner/gyms/{gym_id}")
def owner_events(
    gym_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    gym = db.query(Gym).filter(Gym.gym_id == gym_id).first()
    if not gym:
        raise HTTPException(status_code=404, detail="Gym not found")
    if _role(user) != "gym_owner" or gym.owner_id != user.user_id:
        raise HTTPException(status_code=403, detail="Not authorized to view these events")
    events = (
        db.query(GymEvent)
        .filter(GymEvent.gym_id == gym_id)
        .order_by(GymEvent.starts_at.desc())
        .all()
    )
    return [_event_payload(event) for event in events]


@router.get("/owner/events/{event_id}/registrations")
def owner_event_registrations(
    event_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    event = db.get(GymEvent, event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    gym = db.get(Gym, event.gym_id)
    if not gym or _role(user) != "gym_owner" or gym.owner_id != user.user_id:
        raise HTTPException(status_code=403, detail="Not authorized to view these registrations")
    rows = (
        db.query(GymEventRegistration, User.full_name, User.email)
        .join(User, User.user_id == GymEventRegistration.user_id)
        .filter(GymEventRegistration.event_id == event_id)
        .order_by(GymEventRegistration.created_at)
        .all()
    )
    return [
        {
            **_registration_payload(registration),
            "member_name": cast(str, name),
            "member_email": cast(str, email),
        }
        for registration, name, email in rows
    ]


@router.get("/staff/gyms")
def staff_gyms(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rows = (
        db.query(Gym.gym_id, Gym.name)
        .join(GymStaff, GymStaff.gym_id == Gym.gym_id)
        .filter(GymStaff.user_id == user.user_id, GymStaff.status == "active")
        .distinct()
        .order_by(Gym.name)
        .all()
    )
    return [{"gym_id": gym_id, "name": name} for gym_id, name in rows]


def _check_in_registration(
    registration_id: str,
    *,
    user: User,
    db: Session,
    gym_id: str | None = None,
):
    registration = db.get(GymEventRegistration, registration_id)
    if not registration:
        raise HTTPException(status_code=404, detail="Event registration not found")
    event = db.get(GymEvent, registration.event_id)
    gym = db.get(Gym, event.gym_id) if event else None
    if not gym or (gym_id is not None and gym.gym_id != gym_id):
        raise HTTPException(status_code=404, detail="Event registration not found")

    is_owner = _role(user) == "gym_owner" and gym.owner_id == user.user_id
    is_active_staff = (
        db.query(GymStaff.staff_id)
        .filter(
            GymStaff.gym_id == gym.gym_id,
            GymStaff.user_id == user.user_id,
            GymStaff.status == "active",
        )
        .first()
        is not None
    )
    if not (is_owner or is_active_staff):
        raise HTTPException(status_code=403, detail="Not authorized to check in this ticket")
    if registration.payment and registration.payment.status == "refunded":
        raise HTTPException(status_code=409, detail="This ticket has been refunded")
    updated = db.execute(
        update(GymEventRegistration)
        .where(
            GymEventRegistration.registration_id == registration_id,
            GymEventRegistration.status == "confirmed",
            GymEventRegistration.checked_in_at.is_(None),
        )
        .values(checked_in_at=utc_now(), checked_in_by=user.user_id)
        .execution_options(synchronize_session=False)
    )
    if cast(CursorResult[Any], updated).rowcount != 1:
        db.rollback()
        current = db.get(GymEventRegistration, registration_id)
        if current and current.checked_in_at:
            raise HTTPException(status_code=409, detail="Ticket has already been checked in")
        raise HTTPException(status_code=409, detail="Only confirmed tickets can be checked in")
    db.commit()
    db.refresh(registration)
    return _registration_payload(registration)


@router.post("/owner/registrations/{registration_id}/check-in")
def check_in_event_ticket(
    registration_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return _check_in_registration(registration_id, user=user, db=db)


@router.post("/staff/gyms/{gym_id}/registrations/{registration_id}/check-in")
def staff_check_in_event_ticket(
    gym_id: str,
    registration_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return _check_in_registration(
        registration_id,
        user=user,
        db=db,
        gym_id=gym_id,
    )
