import unittest
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from app.core.time import utc_now
from app.models.events import GymEvent, GymEventRegistration
from app.models.financials import Payment
from app.models.gyms import Gym
from app.models.users import User
from tests import test_payment_phase2 as payments


EVENTS_SERVICE = "app.api.v1.events.razorpay_service"


class GymEventTests(unittest.TestCase):
    tearDown = payments.PaymentPhase2Tests.tearDown
    make_user = payments.PaymentPhase2Tests.make_user

    def setUp(self):
        payments.PaymentPhase2Tests.setUp(self)
        GymEvent.__table__.create(self.engine, checkfirst=True)
        GymEventRegistration.__table__.create(self.engine, checkfirst=True)
        self.owner = self.make_user("event-owner", "gym_owner")
        self.db.add(
            Gym(
                gym_id="event-gym",
                owner_id=self.owner.user_id,
                name="Event Gym",
                address="Kolhapur",
                status="active",
                subscription_tier="basic",
            )
        )
        self.db.commit()

    def create_event(self, *, capacity=2, price="0.00"):
        self.current_user = self.owner
        response = self.client.post(
            "/api/v1/events/owner/gyms/event-gym",
            json={
                "title": "Community workout",
                "starts_at": (utc_now() + timedelta(days=2)).isoformat(),
                "ticket_capacity": capacity,
                "ticket_price": price,
            },
        )
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def test_free_registration_is_idempotent_and_capacity_is_not_oversold(self):
        event = self.create_event(capacity=1)
        self.current_user = self.member
        first = self.client.post(f"/api/v1/events/{event['event_id']}/registrations")
        self.assertEqual(first.status_code, 201, first.text)
        self.assertEqual(first.json()["status"], "confirmed")
        repeated = self.client.post(f"/api/v1/events/{event['event_id']}/registrations")
        self.assertEqual(repeated.status_code, 200, repeated.text)
        self.assertEqual(repeated.json()["registration_id"], first.json()["registration_id"])

        self.current_user = self.other_member
        sold_out = self.client.post(f"/api/v1/events/{event['event_id']}/registrations")
        self.assertEqual(sold_out.status_code, 409, sold_out.text)
        self.db.refresh(self.db.get(GymEvent, event["event_id"]))
        self.assertEqual(self.db.get(GymEvent, event["event_id"]).tickets_claimed, 1)

    def test_paid_registration_uses_server_price_and_requires_verified_payment(self):
        event = self.create_event(capacity=1, price="250.00")
        self.current_user = self.member
        with patch(
            f"{EVENTS_SERVICE}.create_order",
            return_value={"id": "event_order_1", "amount": 25000, "currency": "INR"},
        ) as create_order:
            response = self.client.post(
                f"/api/v1/events/{event['event_id']}/registrations",
                json={"amount": 1},
            )
        self.assertEqual(response.status_code, 201, response.text)
        registration = response.json()
        self.db.commit()
        self.assertEqual(registration["checkout"]["amount"], 25000)
        self.assertEqual(create_order.call_args.kwargs["amount"], Decimal("250.00"))

        verify_path = f"/api/v1/events/registrations/{registration['registration_id']}/verify"
        body = {
            "razorpay_order_id": "event_order_1",
            "razorpay_payment_id": "event_payment_1",
            "razorpay_signature": "test-signature",
        }
        remote = {
            "id": "event_payment_1",
            "order_id": "event_order_1",
            "amount": 25000,
            "currency": "INR",
            "status": "success",
            "fees": 0,
        }
        with patch(f"{EVENTS_SERVICE}.verify_payment_signature", return_value=False):
            rejected = self.client.post(verify_path, json=body)
        self.assertEqual(rejected.status_code, 400, rejected.text)
        self.assertEqual(
            self.db.get(GymEventRegistration, registration["registration_id"]).status,
            "reserved",
        )

        for amount, currency in ((24999, "INR"), (25000, "USD")):
            mismatch = {**remote, "amount": amount, "currency": currency}
            with (
                patch(f"{EVENTS_SERVICE}.verify_payment_signature", return_value=True),
                patch(f"{EVENTS_SERVICE}.fetch_payment", return_value=mismatch),
            ):
                rejected = self.client.post(verify_path, json=body)
            self.assertEqual(rejected.status_code, 400, rejected.text)

        with (
            patch(f"{EVENTS_SERVICE}.verify_payment_signature", return_value=True),
            patch(f"{EVENTS_SERVICE}.fetch_payment", return_value=remote),
        ):
            verified = self.client.post(verify_path, json=body)
        self.assertEqual(verified.status_code, 200, verified.text)
        self.assertEqual(verified.json()["status"], "confirmed")
        self.assertEqual(self.db.query(Payment).one().status, "succeeded")

    def test_event_payment_webhook_confirms_registration_once(self):
        event = self.create_event(capacity=1, price="75.00")
        self.current_user = self.member
        with patch(
            f"{EVENTS_SERVICE}.create_order",
            return_value={"id": "event_order_2", "amount": 7500, "currency": "INR"},
        ):
            response = self.client.post(
                f"/api/v1/events/{event['event_id']}/registrations"
            )
        registration = response.json()
        self.db.commit()
        webhook = {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "event_payment_2",
                        "order_id": "event_order_2",
                        "amount": 7500,
                        "currency": "INR",
                        "status": "captured",
                    }
                }
            },
        }
        with patch("app.api.v1.payments.razorpay_service.verify_webhook_signature", return_value=True):
            for _ in range(2):
                result = self.client.post(
                    "/api/v1/payments/webhook",
                    json=webhook,
                    headers={"x-razorpay-signature": "test"},
                )
                self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(
            self.db.get(GymEventRegistration, registration["registration_id"]).status,
            "confirmed",
        )
        self.assertEqual(self.db.query(GymEventRegistration).count(), 1)

    def test_refunded_ticket_cannot_check_in(self):
        event = self.create_event(capacity=1, price="75.00")
        self.current_user = self.member
        with patch(
            f"{EVENTS_SERVICE}.create_order",
            return_value={"id": "event_order_3", "amount": 7500, "currency": "INR"},
        ):
            registration = self.client.post(
                f"/api/v1/events/{event['event_id']}/registrations"
            ).json()
        self.db.get(GymEventRegistration, registration["registration_id"]).status = "confirmed"
        self.db.query(Payment).one().status = "refunded"
        self.db.commit()
        self.current_user = self.owner
        result = self.client.post(
            f"/api/v1/events/owner/registrations/{registration['registration_id']}/check-in"
        )
        self.assertEqual(result.status_code, 409, result.text)

    def test_ticket_checkin_cannot_be_repeated(self):
        event = self.create_event(capacity=1)
        self.current_user = self.member
        registration = self.client.post(
            f"/api/v1/events/{event['event_id']}/registrations"
        ).json()
        self.current_user = self.owner
        path = f"/api/v1/events/owner/registrations/{registration['registration_id']}/check-in"
        first = self.client.post(path)
        self.assertEqual(first.status_code, 200, first.text)
        second = self.client.post(path)
        self.assertEqual(second.status_code, 409, second.text)
        self.assertEqual(self.db.query(GymEventRegistration).one().checked_in_by, self.owner.user_id)


if __name__ == "__main__":
    unittest.main()
