import unittest
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from sqlalchemy import func

from app.core.time import utc_now
from app.models.financials import Payment, PaymentReconciliationEvent
from app.models.gyms import Gym
from app.models.memberships import GymMembership, GymPlan
from app.models.offers import GymCampaign, GymOffer, GymOfferRedemption
from app.models.referrals import (
    GymReferralAttribution,
    GymReferralCreditLedger,
    GymReferralCreditReservation,
    GymReferralProgram,
    PaymentRefund,
    ReferralIdentity,
)
from app.models.verifications import VerificationApplication
from app.services.gym_referrals import (
    available_credit_paise,
    credit_balance_paise,
    expire_due_referral_credits,
    reconcile_expired_credit_reservation,
)
from tests import test_payment_phase2 as payments

SERVICE = "app.api.v1.gymflow.razorpay_service"


class GymReferralTests(unittest.TestCase):
    tearDown = payments.PaymentPhase2Tests.tearDown
    make_user = payments.PaymentPhase2Tests.make_user
    complete_onboarding = payments.PaymentPhase2Tests.complete_onboarding

    def setUp(self):
        payments.PaymentPhase2Tests.setUp(self)
        for table in (
            GymPlan,
            GymMembership,
            VerificationApplication,
            ReferralIdentity,
            GymReferralProgram,
            GymReferralAttribution,
            GymReferralCreditReservation,
            GymReferralCreditLedger,
            PaymentRefund,
        ):
            table.__table__.create(self.engine, checkfirst=True)
        self.owner = self.make_user("referral-owner", "gym_owner")
        self.other_owner = self.make_user("other-referral-owner", "gym_owner")
        self.db.add(Gym(gym_id="g1", owner_id=self.owner.user_id, name="Test Gym", address="Kolhapur",
                        status="active", subscription_tier="basic"))
        self.db.add(Gym(gym_id="g2", owner_id=self.other_owner.user_id, name="Other Gym", address="Pune",
                        status="active", subscription_tier="basic"))
        self.db.add(VerificationApplication(applicant_type="gym_owner", applicant_id=self.owner.user_id,
                                            status="approved"))
        self.db.add(GymPlan(plan_id="p1", gym_id="g1", name="Quarterly", price_monthly=Decimal("500"),
                            duration_days=90, features=[]))
        self.db.commit()

    def set_user(self, user):
        self.current_user = user

    def test_referral_code_is_stable_and_owner_settings_are_gym_scoped(self):
        code = self.code_for(self.member)
        self.assertEqual(code, self.code_for(self.member))

        self.set_user(self.owner)
        initial = self.client.get("/api/v1/gymflow/owner/gyms/g1/referral-program")
        self.assertEqual(initial.status_code, 200, initial.text)
        self.assertFalse(initial.json()["is_active"])
        denied = self.client.put(
            "/api/v1/gymflow/owner/gyms/g2/referral-program",
            json={"is_active": False, "referrer_credit_paise": 0},
        )
        self.assertEqual(denied.status_code, 403)

        forbidden = self.client.get("/api/v1/gymflow/my-referral-code")
        self.assertEqual(forbidden.status_code, 403)

    def test_owner_can_set_shorter_credit_expiry_within_90_days(self):
        response = self.set_program(
            {
                "is_active": True,
                "invitee_discount_type": None,
                "referrer_credit_paise": 1000,
                "credit_expiry_days": 30,
            }
        )
        self.assertEqual(response["credit_expiry_days"], 30)

        self.set_user(self.owner)
        invalid = self.client.put(
            "/api/v1/gymflow/owner/gyms/g1/referral-program",
            json={
                "is_active": True,
                "invitee_discount_type": None,
                "referrer_credit_paise": 1000,
                "credit_expiry_days": 91,
            },
        )
        self.assertEqual(invalid.status_code, 422, invalid.text)

    def set_program(self, body):
        self.set_user(self.owner)
        response = self.client.put(
            "/api/v1/gymflow/owner/gyms/g1/referral-program",
            json=body,
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.set_user(self.member)
        return response.json()

    def code_for(self, user):
        self.set_user(user)
        response = self.client.get("/api/v1/gymflow/my-referral-code")
        self.assertEqual(response.status_code, 200, response.text)
        self.set_user(self.member)
        return response.json()["referral_code"]

    def join(self, **options):
        self.complete_onboarding()
        with patch(
            f"{SERVICE}.create_order",
            side_effect=lambda **kwargs: {
                "id": "order_referral_1",
                "amount": int(kwargs["amount"] * 100),
                "currency": "INR",
            },
        ):
            response = self.client.post(
                "/api/v1/gymflow/join",
                json={"plan_id": "p1", **options},
            )
        return response

    def verify(self, reference, amount_paise, payment_id="pay_referral_1"):
        with (
            patch(f"{SERVICE}.verify_payment_signature", return_value=True),
            patch(
                f"{SERVICE}.fetch_payment",
                return_value={
                    "id": payment_id,
                    "order_id": "order_referral_1",
                    "amount": amount_paise,
                    "currency": "INR",
                    "status": "success",
                    "fees": 0,
                },
            ),
        ):
            return self.client.post(
                f"/api/v1/gymflow/join/verify/{reference}",
                json={
                    "razorpay_order_id": "order_referral_1",
                    "razorpay_payment_id": payment_id,
                    "razorpay_signature": "test-signature",
                },
            )

    def refund(self, *, refund_id, amount_paise, payment_id="pay_referral_1"):
        event = {
            "event": "refund.processed",
            "payload": {
                "refund": {
                    "entity": {
                        "id": refund_id,
                        "payment_id": payment_id,
                        "amount": amount_paise,
                        "currency": "INR",
                        "status": "processed",
                    }
                }
            },
        }
        with patch(
            "app.api.v1.payments.razorpay_service.verify_webhook_signature",
            return_value=True,
        ):
            return self.client.post(
                "/api/v1/payments/webhook",
                json=event,
                headers={"x-razorpay-signature": "test-signature"},
            )

    def test_referral_discount_and_reward_apply_after_first_capture_only(self):
        self.set_program(
            {
                "is_active": True,
                "invitee_discount_type": "percentage",
                "percentage_basis_points": 1000,
                "referrer_credit_paise": 3000,
            }
        )
        referral_code = self.code_for(self.other_member)
        response = self.join(referral_code=referral_code)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["amount"], 135000)
        self.assertEqual(
            self.db.query(GymReferralCreditLedger).filter_by(user_id=self.other_member.user_id).count(),
            0,
        )

        reference = response.json()["reference"]
        self.assertEqual(self.verify(reference, 135000).status_code, 200)
        self.assertEqual(
            self.verify(reference, 135000).status_code, 200,
        )
        self.assertEqual(
            self.db.query(GymReferralCreditLedger)
            .filter_by(user_id=self.other_member.user_id, entry_type="earned")
            .count(),
            1,
        )
        attribution = self.db.query(GymReferralAttribution).one()
        self.assertEqual(attribution.qualified_payment_id, reference)
        earned = self.db.query(GymReferralCreditLedger).filter_by(
            user_id=self.other_member.user_id,
            entry_type="earned",
        ).one()
        self.assertGreater(earned.expires_at, earned.created_at)
        self.assertLessEqual(
            earned.expires_at - earned.created_at,
            timedelta(days=90),
        )

    def test_expired_credit_spends_oldest_first_and_records_remainder(self):
        now = utc_now()
        old_earned_at = now - timedelta(days=100)
        old_expiry = now - timedelta(days=1)
        newer_earned_at = now - timedelta(days=50)
        self.db.add_all(
            [
                GymReferralCreditLedger(
                    user_id=self.member.user_id,
                    gym_id="g1",
                    entry_type="earned",
                    amount_delta_paise=100,
                    idempotency_key="fifo-old-credit",
                    created_at=old_earned_at,
                    expires_at=old_expiry,
                ),
                GymReferralCreditLedger(
                    user_id=self.member.user_id,
                    gym_id="g1",
                    entry_type="spent",
                    amount_delta_paise=-50,
                    idempotency_key="fifo-oldest-spend",
                    created_at=old_earned_at + timedelta(days=10),
                ),
                GymReferralCreditLedger(
                    user_id=self.member.user_id,
                    gym_id="g1",
                    entry_type="earned",
                    amount_delta_paise=200,
                    idempotency_key="fifo-new-credit",
                    created_at=newer_earned_at,
                    expires_at=now + timedelta(days=40),
                ),
            ]
        )
        self.db.commit()

        result = expire_due_referral_credits(self.db)
        old_grant = self.db.query(GymReferralCreditLedger).filter_by(
            idempotency_key="fifo-old-credit"
        ).one()
        expired = self.db.query(GymReferralCreditLedger).filter_by(
            idempotency_key=f"credit-expiry:{old_grant.ledger_id}"
        ).one()
        self.assertEqual(result["expired"], 1)
        self.assertEqual(expired.amount_delta_paise, -50)
        self.assertEqual(
            available_credit_paise(self.db, user_id=self.member.user_id, gym_id="g1"),
            200,
        )

    def test_reserved_credit_is_protected_when_its_grant_expires(self):
        now = utc_now()
        earned_at = now - timedelta(days=100)
        expires_at = now - timedelta(minutes=5)
        grant = GymReferralCreditLedger(
            user_id=self.member.user_id,
            gym_id="g1",
            entry_type="earned",
            amount_delta_paise=500,
            idempotency_key="reserved-expiring-credit",
            created_at=earned_at,
            expires_at=expires_at,
        )
        self.db.add(grant)
        self.db.flush()
        payment = Payment(
            payment_id="payment-reserved-expiry",
            user_id=self.member.user_id,
            gym_id="g1",
            amount=Decimal("1.00"),
            fee=Decimal("0"),
            net_amount=Decimal("1.00"),
            status="pending",
            payment_type="other",
            provider="razorpay",
            payment_metadata={},
        )
        self.db.add(payment)
        self.db.flush()
        reservation = GymReferralCreditReservation(
            user_id=self.member.user_id,
            gym_id="g1",
            payment_id=payment.payment_id,
            amount_paise=300,
            status="reserved",
            reserved_until=now + timedelta(minutes=20),
            created_at=expires_at - timedelta(minutes=5),
        )
        self.db.add(reservation)
        self.db.commit()

        result = expire_due_referral_credits(self.db)
        self.assertEqual(result["deferred"], 1)
        self.assertEqual(result["expired"], 0)
        self.assertIsNone(
            self.db.query(GymReferralCreditLedger).filter_by(
                idempotency_key=f"credit-expiry:{grant.ledger_id}"
            ).first()
        )
        reservation.status = "released"
        self.db.commit()
        result = expire_due_referral_credits(self.db)
        expired = self.db.query(GymReferralCreditLedger).filter_by(
            idempotency_key=f"credit-expiry:{grant.ledger_id}"
        ).one()
        self.assertEqual(result["expired"], 1)
        self.assertEqual(expired.amount_delta_paise, -500)
        self.assertEqual(
            available_credit_paise(self.db, user_id=self.member.user_id, gym_id="g1"),
            0,
        )

    def test_referral_self_use_and_benefit_stacking_are_rejected(self):
        self.set_program(
            {
                "is_active": True,
                "invitee_discount_type": None,
                "referrer_credit_paise": 1000,
            }
        )
        own_code = self.code_for(self.member)
        self.complete_onboarding()
        with patch(f"{SERVICE}.create_order") as create_order:
            response = self.client.post(
                "/api/v1/gymflow/join",
                json={"plan_id": "p1", "referral_code": own_code, "offer_code": "SAVE10"},
            )
        self.assertEqual(response.status_code, 400)
        create_order.assert_not_called()
        self.assertEqual(
            self.client.post(
                "/api/v1/gymflow/join",
                json={"plan_id": "p1", "referral_code": own_code},
            ).status_code,
            400,
        )
        self.assertEqual(self.db.query(GymReferralAttribution).count(), 0)

    def test_credit_and_referral_discount_cannot_be_stacked(self):
        self.set_program(
            {
                "is_active": True,
                "invitee_discount_type": "fixed",
                "amount_paise": 1000,
                "referrer_credit_paise": 1000,
            }
        )
        self.db.add(
            GymReferralCreditLedger(
                user_id=self.member.user_id,
                gym_id="g1",
                entry_type="earned",
                amount_delta_paise=1000,
                idempotency_key="stack-credit",
            )
        )
        self.db.commit()
        referral_code = self.code_for(self.other_member)
        self.complete_onboarding()
        with patch(f"{SERVICE}.create_order") as create_order:
            response = self.client.post(
                "/api/v1/gymflow/join",
                json={"plan_id": "p1", "referral_code": referral_code, "use_credit": True},
            )
        self.assertEqual(response.status_code, 400)
        create_order.assert_not_called()
        self.assertEqual(self.db.query(GymReferralAttribution).count(), 0)

    def test_credit_is_reserved_spent_and_restored_proportionally_on_refund(self):
        self.db.add(
            GymReferralCreditLedger(
                user_id=self.member.user_id,
                gym_id="g1",
                entry_type="earned",
                amount_delta_paise=5000,
                idempotency_key="seed-credit",
            )
        )
        self.db.commit()
        response = self.join(use_credit=True)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["amount"], 145000)
        self.assertEqual(self.db.query(GymReferralCreditReservation).one().status, "reserved")
        reference = response.json()["reference"]
        payment = self.db.get(Payment, reference)
        self.assertIn("credit_reservation_id", payment.payment_metadata)
        self.assertEqual(self.verify(reference, 145000).status_code, 200)
        reservation = self.db.query(GymReferralCreditReservation).one()
        self.assertEqual(reservation.status, "spent")
        self.assertEqual(reservation.amount_paise, 5000)

        membership = self.db.query(GymMembership).filter_by(payment_id=reference).one()
        first = self.refund(refund_id="rfnd_partial_1", amount_paise=72500)
        self.db.refresh(membership)
        self.assertEqual(membership.status, "active")
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(self.refund(refund_id="rfnd_partial_1", amount_paise=72500).status_code, 200)
        self.assertEqual(reservation.restored_paise, 2500)
        second = self.refund(refund_id="rfnd_partial_2", amount_paise=72500)
        self.assertEqual(second.status_code, 200, second.text)
        self.assertEqual(reservation.restored_paise, 5000)
        self.assertEqual(self.db.get(Payment, reference).status, "refunded")
        self.db.refresh(membership)
        self.assertEqual(membership.status, "cancelled")
        restored = self.db.query(GymReferralCreditLedger).filter_by(entry_type="spent_restored").all()
        self.assertEqual(sum(row.amount_delta_paise for row in restored), 5000)
        self.assertEqual(self.db.query(PaymentRefund).filter_by(status="processed").count(), 2)

    def test_refund_signature_is_required(self):
        payment = Payment(
            payment_id="payment-refund-signature",
            user_id=self.member.user_id,
            gym_id="g1",
            amount=Decimal("10.00"),
            fee=Decimal("0"),
            net_amount=Decimal("10.00"),
            status="succeeded",
            payment_type="other",
            provider="razorpay",
            provider_payment_id="pay_signature",
            payment_metadata={},
        )
        self.db.add(payment)
        self.db.commit()
        event = {
            "event": "refund.processed",
            "payload": {
                "refund": {"entity": {
                    "id": "rfnd_signature",
                    "payment_id": "pay_signature",
                    "amount": 1000,
                    "currency": "INR",
                }}
            },
        }
        with patch(
            "app.api.v1.payments.razorpay_service.verify_webhook_signature",
            return_value=False,
        ):
            response = self.client.post(
                "/api/v1/payments/webhook",
                json=event,
                headers={"x-razorpay-signature": "invalid"},
            )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.db.query(PaymentRefund).count(), 0)
        self.assertEqual(self.db.get(Payment, payment.payment_id).status, "succeeded")

    def test_refund_reverses_spent_reward_into_negative_balance(self):
        self.set_program(
            {
                "is_active": True,
                "invitee_discount_type": None,
                "referrer_credit_paise": 3000,
            }
        )
        referral_code = self.code_for(self.other_member)
        response = self.join(referral_code=referral_code)
        self.assertEqual(response.status_code, 200, response.text)
        reference = response.json()["reference"]
        self.assertEqual(self.verify(reference, 150000).status_code, 200)
        self.db.add(
            GymReferralCreditLedger(
                user_id=self.other_member.user_id,
                gym_id="g1",
                entry_type="spent",
                amount_delta_paise=-2000,
                idempotency_key="spent-before-refund",
            )
        )
        self.db.commit()

        response = self.refund(refund_id="rfnd_reward", amount_paise=75000)
        self.assertEqual(response.status_code, 200, response.text)
        attribution = self.db.query(GymReferralAttribution).one()
        self.assertEqual(attribution.reward_reversed_paise, 1500)
        ledger_balance = (
            self.db.query(GymReferralCreditLedger)
            .filter_by(user_id=self.other_member.user_id, gym_id="g1")
            .with_entities(func.sum(GymReferralCreditLedger.amount_delta_paise))
            .scalar()
        )
        self.assertEqual(ledger_balance, -500)
        review = self.db.query(PaymentReconciliationEvent).filter_by(
            provider_event="referral.refund_review",
        ).one()
        self.assertEqual(review.payload["shortfall_paise"], 500)

    def test_late_capture_after_released_credit_reservation_debits_negative_balance(self):
        self.db.add(
            GymReferralCreditLedger(
                user_id=self.member.user_id,
                gym_id="g1",
                entry_type="earned",
                amount_delta_paise=5000,
                idempotency_key="late-seed-credit",
                expires_at=utc_now() + timedelta(days=1),
            )
        )
        self.db.commit()
        response = self.join(use_credit=True)
        self.assertEqual(response.status_code, 200, response.text)
        reservation = self.db.query(GymReferralCreditReservation).one()
        payment = self.db.get(Payment, reservation.payment_id)
        reservation.reserved_until = utc_now() - timedelta(minutes=1)
        reservation.next_reconcile_at = None
        self.db.commit()

        provider = type(
            "Provider",
            (),
            {
                "fetch_order": lambda _self, _order_id: {
                    "id": "order_referral_1",
                    "amount": 145000,
                    "currency": "INR",
                },
                "fetch_order_payments": lambda _self, _order_id: [],
            },
        )()
        self.assertEqual(
            reconcile_expired_credit_reservation(
                self.db, reservation.reservation_id, razorpay_service=provider
            ),
            "released",
        )
        grant = self.db.query(GymReferralCreditLedger).filter_by(
            idempotency_key="late-seed-credit"
        ).one()
        grant.expires_at = utc_now() - timedelta(seconds=1)
        self.db.commit()
        expire_due_referral_credits(self.db)
        self.assertEqual(
            available_credit_paise(self.db, user_id=self.member.user_id, gym_id="g1"),
            0,
        )
        self.assertEqual(self.verify(payment.payment_id, 145000).status_code, 200)
        self.assertEqual(payment.amount, Decimal("1450.00"))
        balance = credit_balance_paise(
            self.db,
            user_id=self.member.user_id,
            gym_id="g1",
        )
        self.assertEqual(balance, -5000)
        self.assertEqual(
            self.db.query(PaymentReconciliationEvent)
            .filter_by(provider_event="referral.credit_late_capture")
            .count(),
            1,
        )


if __name__ == "__main__":
    unittest.main()
