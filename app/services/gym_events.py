from typing import Any, cast

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.financials import Payment
from app.models.events import GymEventRegistration

EVENT_TICKET_KIND = "gym_event_ticket"


def is_event_ticket_payment(payment: Payment) -> bool:
    metadata = cast(dict[str, Any] | None, payment.payment_metadata)
    return (
        cast(str, payment.provider) == "razorpay"
        and (metadata or {}).get("kind") == EVENT_TICKET_KIND
    )


def confirm_event_registration(db: Session, payment: Payment) -> GymEventRegistration:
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
    setattr(registration, "status", "confirmed")
    return registration
