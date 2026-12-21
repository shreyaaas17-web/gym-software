"""Send queued notification deliveries outside API request handling.

Run locally with ``python -m app.workers.notification_outbox``. In production,
run the same command as a supervised background process alongside the API.
"""
import argparse
import logging
import time
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import and_, or_, select, update
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.time import utc_now
from app.models.notifications import (
    DeviceToken,
    Notification,
    NotificationOutbox,
    NotificationPreference,
    NotificationRecipient,
)
from app.services.fcm_service import fcm_service

logger = logging.getLogger(__name__)
LOCK_LEASE = timedelta(minutes=5)
MAX_ATTEMPTS = 5
BASE_BACKOFF_SECONDS = 30
MAX_BACKOFF_SECONDS = 3600


def _claim_filter(now, stale_before):
    return or_(
        and_(
            NotificationOutbox.status == "pending",
            NotificationOutbox.available_at <= now,
        ),
        and_(
            NotificationOutbox.status == "processing",
            NotificationOutbox.locked_at <= stale_before,
        ),
    )


def claim_pending_deliveries(
    db: Session,
    *,
    limit: int = 1,
    worker_id: str | None = None,
) -> list[NotificationOutbox]:
    """Atomically claim due deliveries; SQLite uses a conditional UPDATE."""
    now = utc_now()
    stale_before = now - LOCK_LEASE
    worker_id = worker_id or str(uuid4())
    eligible = _claim_filter(now, stale_before)
    dialect_name = db.get_bind().dialect.name

    if dialect_name == "sqlite":
        candidate_ids = (
            select(NotificationOutbox.delivery_id)
            .where(eligible)
            .order_by(NotificationOutbox.created_at, NotificationOutbox.delivery_id)
            .limit(limit)
        )
        db.execute(
            update(NotificationOutbox)
            .where(
                NotificationOutbox.delivery_id.in_(candidate_ids),
                eligible,
            )
            .values(status="processing", locked_at=now, worker_id=worker_id)
            .execution_options(synchronize_session=False)
        )
        db.commit()
        return (
            db.query(NotificationOutbox)
            .filter(
                NotificationOutbox.status == "processing",
                NotificationOutbox.worker_id == worker_id,
            )
            .order_by(NotificationOutbox.created_at, NotificationOutbox.delivery_id)
            .all()
        )

    rows = (
        db.query(NotificationOutbox)
        .filter(eligible)
        .order_by(NotificationOutbox.created_at, NotificationOutbox.delivery_id)
        .with_for_update(skip_locked=dialect_name == "postgresql")
        .limit(limit)
        .all()
    )
    for row in rows:
        row.status = "processing"
        row.locked_at = now
        row.worker_id = worker_id
    db.commit()
    return rows


def _renew_owned_delivery(db: Session, delivery: NotificationOutbox) -> bool:
    now = utc_now()
    result = db.execute(
        update(NotificationOutbox)
        .where(
            NotificationOutbox.delivery_id == delivery.delivery_id,
            NotificationOutbox.status == "processing",
            NotificationOutbox.worker_id == delivery.worker_id,
            NotificationOutbox.locked_at > now - LOCK_LEASE,
        )
        .values(locked_at=now)
        .execution_options(synchronize_session=False)
    )
    db.commit()
    return result.rowcount == 1


def _record_failure(
    delivery: NotificationOutbox,
    *,
    error: str,
    invalid_token: bool = False,
) -> None:
    now = utc_now()
    delivery.attempt_count += 1
    delivery.last_error = error
    if invalid_token or delivery.attempt_count >= MAX_ATTEMPTS:
        delivery.status = "failed"
    else:
        delay = min(
            BASE_BACKOFF_SECONDS * (2 ** (delivery.attempt_count - 1)),
            MAX_BACKOFF_SECONDS,
        )
        delivery.status = "pending"
        delivery.available_at = now + timedelta(seconds=delay)

    delivery.locked_at = None
    delivery.worker_id = None


def process_pending_deliveries(db: Session, *, limit: int = 100) -> dict[str, int]:
    claimed_count = 0
    delivered = 0
    failed = 0
    deferred = 0

    for _ in range(max(0, limit)):
        claimed = claim_pending_deliveries(db, limit=1)
        if not claimed:
            break
        claimed_count += 1
        delivery = claimed[0]

        if not _renew_owned_delivery(db, delivery):
            db.rollback()
            continue

        try:
            delivery = db.query(NotificationOutbox).filter(
                NotificationOutbox.delivery_id == delivery.delivery_id,
                NotificationOutbox.status == "processing",
                NotificationOutbox.worker_id == delivery.worker_id,
            ).first()
            if not delivery:
                db.rollback()
                continue

            recipient = db.get(NotificationRecipient, delivery.recipient_id)
            notification = (
                db.get(Notification, recipient.notification_id) if recipient else None
            )
            token = db.get(DeviceToken, delivery.device_token_id) if delivery.device_token_id else None
            if not recipient or not notification:
                delivery.status = "failed"
                delivery.last_error = "Notification recipient or notification is missing."
                delivery.locked_at = None
                delivery.worker_id = None
                failed += 1
                db.commit()
                continue
            if not token or not token.is_active:
                delivery.status = "failed"
                delivery.last_error = "Device token is missing or inactive."
                delivery.locked_at = None
                delivery.worker_id = None
                failed += 1
                db.commit()
                continue

            if not fcm_service.enabled:
                delivery.status = "pending"
                delivery.locked_at = None
                delivery.worker_id = None
                db.commit()
                deferred += 1
                break

            preference = db.get(NotificationPreference, recipient.user_id)
            if preference is not None and not preference.push_enabled:
                delivery.status = "cancelled"
                delivery.last_error = "Push notifications are disabled by the user."
                delivery.locked_at = None
                delivery.worker_id = None
                db.commit()
                continue

            payload = {
                "type": "notification",
                "notification_id": notification.notification_id,
                **(recipient.data or {}),
            }
            outcome = fcm_service._send_fcm(
                tokens=[token.fcm_token],
                title=notification.title,
                body=notification.message,
                data=payload,
                image_url=notification.image_url,
            )
            token_result = (outcome.get("results") or [{}])[0]
            if token_result.get("error") == "push_disabled":
                delivery.status = "pending"
                delivery.locked_at = None
                delivery.worker_id = None
                db.commit()
                deferred += 1
                break

            if token_result.get("success"):
                delivery.attempt_count += 1
                delivered_at = utc_now()
                delivery.status = "delivered"
                delivery.delivered_at = delivered_at
                delivery.last_error = None
                recipient.delivered_at = delivered_at
                if notification.sent_at is None:
                    notification.sent_at = delivered_at
                delivered += 1
            else:
                error = token_result.get("error") or "Push delivery failed."
                invalid_token = bool(token_result.get("invalid_token"))
                if invalid_token:
                    token.is_active = False
                _record_failure(
                    delivery,
                    error=error,
                    invalid_token=invalid_token,
                )
                failed += 1

            if token_result.get("success"):
                delivery.locked_at = None
                delivery.worker_id = None
            db.commit()
        except Exception as error:
            logger.exception("Notification delivery %s failed", delivery.delivery_id)
            db.rollback()
            delivery = db.query(NotificationOutbox).filter(
                NotificationOutbox.delivery_id == delivery.delivery_id,
                NotificationOutbox.status == "processing",
                NotificationOutbox.worker_id == delivery.worker_id,
            ).first()
            if delivery:
                _record_failure(delivery, error=str(error))
                db.commit()
            failed += 1

    return {
        "claimed": claimed_count,
        "delivered": delivered,
        "failed": failed,
        "deferred": deferred,
    }


def run_worker(*, poll_seconds: float = 2.0, batch_size: int = 100, once: bool = False) -> None:
    while True:
        with SessionLocal() as db:
            result = process_pending_deliveries(db, limit=batch_size)
        logger.info("Notification outbox batch: %s", result)
        if once:
            return
        time.sleep(poll_seconds)


def main() -> None:
    parser = argparse.ArgumentParser(description="Notification outbox worker")
    parser.add_argument("--once", action="store_true", help="Process one batch and exit")
    parser.add_argument("--poll-seconds", type=float, default=2.0)
    parser.add_argument("--batch-size", type=int, default=100)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    run_worker(
        poll_seconds=args.poll_seconds,
        batch_size=args.batch_size,
        once=args.once,
    )


if __name__ == "__main__":
    main()
