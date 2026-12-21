"""Reconcile expired gym offer checkouts outside API requests."""
import argparse
import logging
import time

from app.core.database import SessionLocal
from app.services.gym_offers import reconcile_due_redemptions
from app.services.razorpay_service import RazorpayService

logger = logging.getLogger(__name__)


def run_once(limit: int = 100) -> dict[str, int]:
    db = SessionLocal()
    try:
        return reconcile_due_redemptions(
            db, razorpay_service=RazorpayService(), limit=limit
        )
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
            logger.info("Offer reservation reconciliation: %s", result)
        except Exception:
            if args.once:
                raise
            logger.exception("Offer reservation pass failed; retrying")
        if args.once:
            break
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
