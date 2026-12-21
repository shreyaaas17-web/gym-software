"""Reconcile expired offer, referral-credit, and event-ticket checkouts."""
import argparse
import logging
import time

from app.core.database import SessionLocal
from app.services.gym_offers import reconcile_due_redemptions
from app.services.gym_referrals import (
    expire_due_referral_credits,
    reconcile_due_credit_reservations,
)
from app.services.gym_events import reconcile_due_event_registrations
from app.services.razorpay_service import RazorpayService

logger = logging.getLogger(__name__)


def run_once(limit: int = 100) -> dict[str, int]:
    db = SessionLocal()
    try:
        service = RazorpayService()
        offers = reconcile_due_redemptions(
            db, razorpay_service=service, limit=limit
        )
        credits = reconcile_due_credit_reservations(
            db, razorpay_service=service, limit=limit
        )
        events = reconcile_due_event_registrations(
            db, razorpay_service=service, limit=limit
        )
        expired_credits = expire_due_referral_credits(db, limit=limit)
        return {
            "offer_checked": offers["checked"],
            "offer_released": offers["released"],
            "offer_retained": offers["retained"],
            "credit_checked": credits["checked"],
            "credit_released": credits["released"],
            "credit_retained": credits["retained"],
            "event_checked": events["checked"],
            "event_released": events["released"],
            "event_retained": events["retained"],
            "credit_expiry_checked": expired_credits["checked"],
            "credit_expiry_applied": expired_credits["expired"],
            "credit_expiry_deferred": expired_credits["deferred"],
        }
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="Run one reconciliation pass.")
    parser.add_argument("--interval", type=int, default=60, help="Seconds between passes.")
    parser.add_argument("--limit", type=int, default=100, help="Maximum reservations per pass.")
    args = parser.parse_args()
    if args.interval < 1 or args.limit < 1:
        parser.error("--interval and --limit must be positive.")

    logging.basicConfig(level=logging.INFO)
    while True:
        try:
            result = run_once(args.limit)
            logger.info("Payment reservation reconciliation: %s", result)
        except Exception:
            if args.once:
                raise
            logger.exception("Offer reservation pass failed; retrying")
        if args.once:
            break
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
