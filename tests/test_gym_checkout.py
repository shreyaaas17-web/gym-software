import unittest
from decimal import Decimal
from unittest.mock import patch

from app.models.financials import Invoice, Payment
from app.models.gyms import Gym
from app.models.member_profiles import MemberProfile
from app.models.memberships import GymMembership, GymPlan
from app.models.verifications import VerificationApplication
from tests import test_payment_phase2 as payments

SERVICE = "app.api.v1.gymflow.razorpay_service"


class GymCheckoutTests(unittest.TestCase):
    # Reuse the payment test fixtures without re-running those tests.
    tearDown = payments.PaymentPhase2Tests.tearDown
    make_user = payments.PaymentPhase2Tests.make_user
    complete_onboarding = payments.PaymentPhase2Tests.complete_onboarding

    def setUp(self):
        payments.PaymentPhase2Tests.setUp(self)
        for table in (GymPlan, GymMembership, VerificationApplication):
            table.__table__.create(self.engine, checkfirst=True)
        owner = self.make_user("gym-owner", "gym_owner")
        self.db.add(Gym(gym_id="g1", owner_id=owner.user_id, name="Test Gym", address="Kolhapur",
                        status="active", subscription_tier="basic"))
        self.db.add(VerificationApplication(applicant_type="gym_owner", applicant_id=owner.user_id,
                                            status="approved"))
        self.db.add(GymPlan(plan_id="p1", gym_id="g1", name="Quarterly", price_monthly=Decimal("500"),
                            duration_days=90, features=[]))
        self.db.commit()

    def join(self):
        order = {"id": "order_gym_1", "amount": 150000, "currency": "INR"}
        with patch(f"{SERVICE}.create_order", return_value=order):
            return self.client.post("/api/v1/gymflow/join", json={"plan_id": "p1", "amount": 1})

    def verify(self, reference, valid=True):
        remote = {
            "id": "pay_1",
            "order_id": "order_gym_1",
            "amount": 150000,
            "currency": "INR",
            "status": "success",
            "fees": 0,
        }
        body = {"razorpay_order_id": "order_gym_1", "razorpay_payment_id": "pay_1", "razorpay_signature": "s"}
        with patch(f"{SERVICE}.verify_payment_signature", return_value=valid), \
                patch(f"{SERVICE}.fetch_payment", return_value=remote):
            return self.client.post(f"/api/v1/gymflow/join/verify/{reference}", json=body)

    def test_join_requires_onboarding(self):
        self.assertEqual(self.join().status_code, 409)

    def test_join_uses_server_plan_price(self):
        self.complete_onboarding()
        order = {"id": "order_gym_1", "amount": 150000, "currency": "INR"}
        with patch(f"{SERVICE}.create_order", return_value=order) as create_order:
            response = self.client.post(
                "/api/v1/gymflow/join",
                json={"plan_id": "p1", "amount": 1},
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["amount"], 150000)
        self.assertEqual(create_order.call_args.kwargs["amount"], Decimal("1500"))

    def test_bad_signature_activates_nothing(self):
        self.complete_onboarding()
        reference = self.join().json()["reference"]
        self.assertEqual(self.verify(reference, valid=False).status_code, 400)
        self.assertEqual(self.db.query(GymMembership).count(), 0)

    def test_amount_or_currency_mismatch_does_not_activate_membership(self):
        self.complete_onboarding()
        reference = self.join().json()["reference"]
        for amount, currency in ((149999, "INR"), (150000, "USD")):
            with (
                patch(f"{SERVICE}.verify_payment_signature", return_value=True),
                patch(
                    f"{SERVICE}.fetch_payment",
                    return_value={
                        "id": "pay_1",
                        "order_id": "order_gym_1",
                        "amount": amount,
                        "currency": currency,
                        "status": "success",
                    },
                ),
            ):
                response = self.client.post(
                    f"/api/v1/gymflow/join/verify/{reference}",
                    json={
                        "razorpay_order_id": "order_gym_1",
                        "razorpay_payment_id": "pay_1",
                        "razorpay_signature": "s",
                    },
                )
            self.assertEqual(response.status_code, 400, response.text)
            self.db.rollback()
        self.assertEqual(self.db.query(GymMembership).count(), 0)
        self.assertEqual(self.db.query(Invoice).count(), 0)

    def test_verification_requires_onboarding(self):
        self.complete_onboarding()
        reference = self.join().json()["reference"]
        self.db.query(MemberProfile).filter_by(user_id=self.member.user_id).delete()
        self.db.commit()
        response = self.verify(reference)
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(self.db.query(GymMembership).count(), 0)
        self.assertEqual(self.db.query(Invoice).count(), 0)

    def test_verified_payment_activates_once(self):
        self.complete_onboarding()
        first = self.join().json()
        self.assertEqual(first["amount"], 150000)
        self.assertEqual(self.join().json()["reference"], first["reference"])
        for _ in range(2):
            self.assertEqual(self.verify(first["reference"]).status_code, 200)
        self.assertEqual(self.db.query(GymMembership).count(), 1)
        self.assertEqual(self.db.query(Invoice).count(), 1)
        self.assertEqual(self.db.query(Payment).count(), 1)

    def test_reused_provider_payment_id_cannot_activate_another_membership(self):
        self.complete_onboarding()
        first = self.join().json()
        self.assertEqual(self.verify(first["reference"]).status_code, 200)
        second = Payment(
            payment_id="payment_second",
            user_id=self.member.user_id,
            gym_id="g1",
            amount=Decimal("1500"),
            net_amount=Decimal("1500"),
            status="pending",
            payment_type="other",
            provider="razorpay",
            payment_metadata={
                "kind": "gym_membership",
                "plan_id": "p1",
                "plan_name": "Quarterly",
                "gym_name": "Test Gym",
                "duration_days": 90,
                "razorpay_order_id": "order_gym_2",
                "currency": "INR",
            },
        )
        self.db.add(second)
        self.db.commit()
        with (
            patch(f"{SERVICE}.verify_payment_signature", return_value=True),
            patch(
                f"{SERVICE}.fetch_payment",
                return_value={
                    "id": "pay_1",
                    "order_id": "order_gym_2",
                    "amount": 150000,
                    "currency": "INR",
                    "status": "success",
                    "fees": 0,
                },
            ),
        ):
            response = self.client.post(
                "/api/v1/gymflow/join/verify/payment_second",
                json={
                    "razorpay_order_id": "order_gym_2",
                    "razorpay_payment_id": "pay_1",
                    "razorpay_signature": "s",
                },
            )
        self.assertEqual(response.status_code, 409, response.text)
        self.db.rollback()
        duplicate_event = {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_1",
                        "order_id": "order_gym_2",
                        "amount": 150000,
                        "currency": "INR",
                        "status": "captured",
                    }
                }
            },
        }
        with patch("app.api.v1.payments.razorpay_service.verify_webhook_signature", return_value=True):
            webhook = self.client.post(
                "/api/v1/payments/webhook",
                json=duplicate_event,
                headers={"x-razorpay-signature": "s"},
            )
        self.assertEqual(webhook.status_code, 200, webhook.text)
        self.assertEqual(self.db.get(Payment, "payment_second").status, "pending")
        self.assertEqual(self.db.query(GymMembership).count(), 1)
        self.assertEqual(self.db.query(Invoice).count(), 1)
        self.assertEqual(self.join().status_code, 409)

    def test_repeated_webhook_activates_once(self):
        self.complete_onboarding()
        self.join()
        self.db.commit()
        event = {"event": "payment.captured", "payload": {"payment": {"entity": {
            "id": "pay_1", "order_id": "order_gym_1", "amount": 150000, "currency": "INR", "status": "captured"}}}}
        with patch("app.api.v1.payments.razorpay_service.verify_webhook_signature", return_value=True):
            for _ in range(2):
                response = self.client.post("/api/v1/payments/webhook", json=event,
                                            headers={"x-razorpay-signature": "s"})
                self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.db.query(GymMembership).count(), 1)
        self.assertEqual(self.db.query(Invoice).count(), 1)
