import unittest
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from fastapi import HTTPException
from app.models.financials import Invoice, Payment
from app.models.gyms import Gym
from app.models.member_profiles import MemberProfile
from app.models.memberships import GymMembership, GymPlan
from app.models.offers import GymOfferRedemption
from app.models.financials import PaymentReconciliationEvent
from app.models.verifications import VerificationApplication
from app.core.time import utc_now
from app.services.gym_offers import reconcile_expired_redemption
from app.services.razorpay_service import RazorpayService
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
        self.owner = self.make_user("gym-owner", "gym_owner")
        self.db.add(Gym(gym_id="g1", owner_id=self.owner.user_id, name="Test Gym", address="Kolhapur",
                        status="active", subscription_tier="basic"))
        self.db.add(VerificationApplication(applicant_type="gym_owner", applicant_id=self.owner.user_id,
                                            status="approved"))
        self.db.add(GymPlan(plan_id="p1", gym_id="g1", name="Quarterly", price_monthly=Decimal("500"),
                            duration_days=90, features=[]))
        self.db.commit()

    def join(self, offer_code=None, order_amount=150000):
        order = {"id": "order_gym_1", "amount": order_amount, "currency": "INR"}
        with patch(f"{SERVICE}.create_order", return_value=order):
            payload = {"plan_id": "p1"}
            if offer_code:
                payload["offer_code"] = offer_code
            return self.client.post("/api/v1/gymflow/join", json=payload)

    def verify(self, reference, valid=True, amount=150000):
        remote = {
            "id": "pay_1",
            "order_id": "order_gym_1",
            "amount": amount,
            "currency": "INR",
            "status": "success",
            "fees": 0,
        }
        body = {"razorpay_order_id": "order_gym_1", "razorpay_payment_id": "pay_1", "razorpay_signature": "s"}
        with patch(f"{SERVICE}.verify_payment_signature", return_value=valid), \
                patch(f"{SERVICE}.fetch_payment", return_value=remote):
            return self.client.post(f"/api/v1/gymflow/join/verify/{reference}", json=body)

    def create_offer(self, code="SAVE10", discount_type="percentage", value=1000):
        self.current_user = self.owner
        campaign = self.client.post(
            "/api/v1/gymflow/owner/gyms/g1/campaigns",
            json={"name": "Launch", "description": "First month campaign"},
        )
        self.assertEqual(campaign.status_code, 200, campaign.text)
        now = utc_now()
        body = {
            "code": code,
            "discount_type": discount_type,
            "starts_at": (now - timedelta(days=1)).isoformat(),
            "ends_at": (now + timedelta(days=1)).isoformat(),
        }
        if discount_type == "percentage":
            body["percentage_basis_points"] = value
        else:
            body["amount_paise"] = value
        offer = self.client.post(
            f"/api/v1/gymflow/owner/campaigns/{campaign.json()['campaign_id']}/offers",
            json=body,
        )
        self.assertEqual(offer.status_code, 200, offer.text)
        self.current_user = self.member
        return offer.json()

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

    def test_offer_price_is_calculated_and_reserved_on_server(self):
        self.complete_onboarding()
        self.create_offer()
        order = {"id": "order_offer_1", "amount": 135000, "currency": "INR"}
        with patch(f"{SERVICE}.create_order", return_value=order) as create_order:
            first = self.client.post(
                "/api/v1/gymflow/join",
                json={"plan_id": "p1", "offer_code": "save10"},
            )
            again = self.client.post(
                "/api/v1/gymflow/join",
                json={"plan_id": "p1", "offer_code": "SAVE10"},
            )
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.json()["amount"], 135000)
        self.assertEqual(first.json()["discount_amount"], 15000)
        self.assertEqual(again.json()["reference"], first.json()["reference"])
        create_order.assert_called_once()
        redemption = self.db.query(GymOfferRedemption).one()
        self.assertEqual(redemption.base_amount_paise, 150000)
        self.assertEqual(redemption.discount_paise, 15000)
        self.assertEqual(redemption.payable_paise, 135000)

    def test_overlapping_offer_checkouts_do_not_create_two_orders(self):
        self.complete_onboarding()
        self.create_offer()
        calls = []
        overlapping = []

        def create_order(**kwargs):
            calls.append(kwargs)
            if len(calls) == 1:
                overlapping.append(
                    self.client.post(
                        "/api/v1/gymflow/join",
                        json={"plan_id": "p1", "offer_code": "SAVE10"},
                    )
                )
            return {"id": "order_offer_1", "amount": 135000, "currency": "INR"}

        with patch(f"{SERVICE}.create_order", side_effect=create_order):
            first = self.client.post(
                "/api/v1/gymflow/join",
                json={"plan_id": "p1", "offer_code": "SAVE10"},
            )
            retry = self.client.post(
                "/api/v1/gymflow/join",
                json={"plan_id": "p1", "offer_code": "SAVE10"},
            )
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(overlapping[0].status_code, 409)
        self.assertEqual(retry.json()["reference"], first.json()["reference"])
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.db.query(GymOfferRedemption).count(), 1)

    def test_offer_code_works_after_abandoned_full_price_checkout(self):
        self.complete_onboarding()
        self.create_offer()
        full_price = self.join()
        self.assertEqual(full_price.status_code, 200, full_price.text)
        with patch(
            f"{SERVICE}.create_order",
            return_value={"id": "order_gym_2", "amount": 135000, "currency": "INR"},
        ):
            discounted = self.client.post(
                "/api/v1/gymflow/join",
                json={"plan_id": "p1", "offer_code": "SAVE10"},
            )
        self.assertEqual(discounted.status_code, 200, discounted.text)
        self.assertEqual(discounted.json()["amount"], 135000)
        self.assertNotEqual(discounted.json()["reference"], full_price.json()["reference"])

    def test_fixed_offer_cannot_reduce_price_below_one_rupee(self):
        self.complete_onboarding()
        self.create_offer(code="BIGSAVE", discount_type="fixed", value=200000)
        order = {"id": "order_offer_1", "amount": 100, "currency": "INR"}
        with patch(f"{SERVICE}.create_order", return_value=order) as create_order:
            response = self.client.post(
                "/api/v1/gymflow/join",
                json={"plan_id": "p1", "offer_code": "BIGSAVE"},
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["amount"], 100)
        self.assertEqual(create_order.call_args.kwargs["amount"], Decimal("1"))

    def test_expired_abandoned_checkout_is_released_after_provider_check(self):
        self.complete_onboarding()
        self.create_offer()
        response = self.join(offer_code="SAVE10", order_amount=135000)
        redemption = self.db.query(GymOfferRedemption).one()
        redemption.reserved_until = utc_now() - timedelta(seconds=1)
        redemption.next_reconcile_at = utc_now() - timedelta(seconds=1)
        self.db.commit()
        with (
            patch.object(
                RazorpayService,
                "fetch_order",
                return_value={"id": "order_gym_1", "amount": 135000, "currency": "INR"},
            ) as fetch_order,
            patch.object(RazorpayService, "fetch_order_payments", return_value=[]) as fetch_payments,
        ):
            result = reconcile_expired_redemption(
                self.db, redemption.redemption_id, razorpay_service=RazorpayService()
            )
        self.assertEqual(result, "released")
        fetch_order.assert_called_once_with("order_gym_1")
        fetch_payments.assert_called_once_with("order_gym_1")
        self.assertEqual(self.db.get(GymOfferRedemption, redemption.redemption_id).status, "released")
        self.assertEqual(response.status_code, 200)

    def test_expired_checkout_with_captured_payment_is_fulfilled(self):
        self.complete_onboarding()
        self.create_offer()
        response = self.join(offer_code="SAVE10", order_amount=135000)
        redemption = self.db.query(GymOfferRedemption).one()
        redemption.reserved_until = utc_now() - timedelta(seconds=1)
        redemption.next_reconcile_at = utc_now() - timedelta(seconds=1)
        self.db.commit()
        with (
            patch.object(
                RazorpayService,
                "fetch_order",
                return_value={"id": "order_gym_1", "amount": 135000, "currency": "INR"},
            ),
            patch.object(
                RazorpayService,
                "fetch_order_payments",
                return_value=[{
                    "id": "pay_1",
                    "order_id": "order_gym_1",
                    "amount": 135000,
                    "currency": "INR",
                    "status": "captured",
                    "fee": 0,
                }],
            ),
        ):
            result = reconcile_expired_redemption(
                self.db, redemption.redemption_id, razorpay_service=RazorpayService()
            )
        self.assertEqual(result, "redeemed")
        self.assertEqual(self.db.get(Payment, response.json()["reference"]).status, "succeeded")
        self.assertEqual(self.db.query(GymMembership).count(), 1)
        self.assertEqual(self.db.query(Invoice).one().amount, Decimal("1350.00"))

    def test_authorized_or_unavailable_provider_check_retains_reservation(self):
        self.complete_onboarding()
        self.create_offer()
        self.join(offer_code="SAVE10", order_amount=135000)
        redemption = self.db.query(GymOfferRedemption).one()
        redemption.reserved_until = utc_now() - timedelta(seconds=1)
        redemption.next_reconcile_at = utc_now() - timedelta(seconds=1)
        self.db.commit()
        with (
            patch.object(
                RazorpayService,
                "fetch_order",
                return_value={"id": "order_gym_1", "amount": 135000, "currency": "INR"},
            ),
            patch.object(
                RazorpayService,
                "fetch_order_payments",
                return_value=[{"status": "authorized"}],
            ),
        ):
            state = reconcile_expired_redemption(
                self.db, redemption.redemption_id, razorpay_service=RazorpayService()
            )
        self.assertEqual(state, "authorized")
        self.assertEqual(self.db.get(GymOfferRedemption, redemption.redemption_id).status, "reserved")

        redemption = self.db.get(GymOfferRedemption, redemption.redemption_id)
        redemption.next_reconcile_at = utc_now() - timedelta(seconds=1)
        self.db.commit()
        with patch.object(
            RazorpayService,
            "fetch_order",
            side_effect=HTTPException(status_code=502, detail="provider unavailable"),
        ):
            state = reconcile_expired_redemption(
                self.db, redemption.redemption_id, razorpay_service=RazorpayService()
            )
        self.assertEqual(state, "retry")
        self.assertEqual(self.db.get(GymOfferRedemption, redemption.redemption_id).status, "reserved")

    def test_late_capture_after_release_uses_quote_and_creates_review_item(self):
        self.complete_onboarding()
        self.create_offer()
        response = self.join(offer_code="SAVE10", order_amount=135000)
        redemption = self.db.query(GymOfferRedemption).one()
        redemption.reserved_until = utc_now() - timedelta(seconds=1)
        redemption.next_reconcile_at = utc_now() - timedelta(seconds=1)
        self.db.commit()
        with (
            patch.object(
                RazorpayService,
                "fetch_order",
                return_value={"id": "order_gym_1", "amount": 135000, "currency": "INR"},
            ),
            patch.object(RazorpayService, "fetch_order_payments", return_value=[]),
        ):
            self.assertEqual(
                reconcile_expired_redemption(
                    self.db, redemption.redemption_id, razorpay_service=RazorpayService()
                ),
                "released",
            )
        verified = self.verify(response.json()["reference"], amount=135000)
        self.assertEqual(verified.status_code, 200, verified.text)
        self.assertEqual(self.db.query(GymMembership).one().amount_paid, Decimal("1350.00"))
        self.assertEqual(self.db.query(Invoice).one().amount, Decimal("1350.00"))
        review = self.db.query(PaymentReconciliationEvent).filter_by(
            provider_event="offer.late_capture_review"
        ).one()
        self.assertEqual(review.payload["quoted_amount_paise"], 135000)

    def test_late_capture_after_offer_reuse_honors_original_quote(self):
        self.complete_onboarding()
        self.create_offer()
        first = self.join(offer_code="SAVE10", order_amount=135000)
        redemption = self.db.query(GymOfferRedemption).one()
        original_payment_id = first.json()["reference"]
        redemption.reserved_until = utc_now() - timedelta(seconds=1)
        redemption.next_reconcile_at = utc_now() - timedelta(seconds=1)
        self.db.commit()
        with (
            patch.object(
                RazorpayService,
                "fetch_order",
                return_value={"id": "order_gym_1", "amount": 135000, "currency": "INR"},
            ),
            patch.object(RazorpayService, "fetch_order_payments", return_value=[]),
        ):
            self.assertEqual(
                reconcile_expired_redemption(
                    self.db, redemption.redemption_id, razorpay_service=RazorpayService()
                ),
                "released",
            )

        with patch(
            f"{SERVICE}.create_order",
            return_value={"id": "order_gym_2", "amount": 135000, "currency": "INR"},
        ):
            reused = self.client.post(
                "/api/v1/gymflow/join",
                json={"plan_id": "p1", "offer_code": "SAVE10"},
            )
        self.assertEqual(reused.status_code, 200, reused.text)
        self.assertNotEqual(reused.json()["reference"], original_payment_id)

        late_capture = self.verify(original_payment_id, amount=135000)
        self.assertEqual(late_capture.status_code, 200, late_capture.text)
        self.assertEqual(self.db.get(Payment, original_payment_id).amount, Decimal("1350.00"))
        self.assertEqual(self.db.query(GymMembership).one().amount_paid, Decimal("1350.00"))
        self.assertEqual(self.db.query(Invoice).one().amount, Decimal("1350.00"))
        current_redemption = self.db.get(GymOfferRedemption, redemption.redemption_id)
        self.assertEqual(current_redemption.payment_id, reused.json()["reference"])
        self.assertEqual(current_redemption.status, "reserved")
        self.assertEqual(
            self.db.query(PaymentReconciliationEvent)
            .filter_by(provider_event="offer.late_capture_review")
            .count(),
            1,
        )

    def test_duplicate_offer_webhooks_create_one_membership_and_invoice(self):
        self.complete_onboarding()
        self.create_offer()
        self.join(offer_code="SAVE10", order_amount=135000)
        self.db.commit()
        event = {
            "event": "payment.captured",
            "payload": {"payment": {"entity": {
                "id": "pay_1",
                "order_id": "order_gym_1",
                "amount": 135000,
                "currency": "INR",
                "status": "captured",
            }}},
        }
        with patch("app.api.v1.payments.razorpay_service.verify_webhook_signature", return_value=True):
            for _ in range(2):
                result = self.client.post(
                    "/api/v1/payments/webhook",
                    json=event,
                    headers={"x-razorpay-signature": "test"},
                )
                self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(self.db.query(GymMembership).count(), 1)
        self.assertEqual(self.db.query(Invoice).count(), 1)
        self.assertEqual(self.db.query(GymOfferRedemption).one().status, "redeemed")
