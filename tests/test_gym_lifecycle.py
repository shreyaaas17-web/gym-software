import unittest
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from app.core.time import utc_now
from app.models.checkins import Checkin
from app.models.financials import Payment
from app.models.memberships import GymMembership
from app.models.referrals import PaymentRefund
from tests.test_gym_checkout import GymCheckoutTests


SERVICE = "app.api.v1.gymflow.razorpay_service"


class GymLifecycleTests(unittest.TestCase):
    setUp = GymCheckoutTests.setUp
    tearDown = GymCheckoutTests.tearDown
    make_user = GymCheckoutTests.make_user
    complete_onboarding = GymCheckoutTests.complete_onboarding
    verify = GymCheckoutTests.verify

    def create_membership(self, *, status="active", payment_id=None):
        now = utc_now()
        membership = GymMembership(
            user_id=self.member.user_id,
            gym_id="g1",
            plan_id="p1",
            plan_name="Quarterly",
            amount_paid=Decimal("1500"),
            payment_method="razorpay",
            payment_id=payment_id,
            status=status,
            starts_at=now - timedelta(days=30),
            ends_at=now + timedelta(days=60),
        )
        self.db.add(membership)
        self.db.commit()
        return membership

    def test_cancellation_is_immediate_and_does_not_issue_a_refund(self):
        payment = Payment(
            payment_id="existing-membership-payment",
            user_id=self.member.user_id,
            gym_id="g1",
            amount=Decimal("1500"),
            fee=Decimal("0"),
            net_amount=Decimal("1500"),
            status="succeeded",
            payment_type="other",
            provider="razorpay",
            payment_metadata={"kind": "gym_membership"},
        )
        self.db.add(payment)
        self.db.commit()
        membership = self.create_membership(payment_id=payment.payment_id)

        response = self.client.post(
            f"/api/v1/gymflow/memberships/{membership.membership_id}/cancel"
        )

        self.assertEqual(response.status_code, 200, response.text)
        self.db.refresh(membership)
        self.db.refresh(payment)
        self.assertEqual(membership.status, "cancelled")
        self.assertIsNotNone(membership.cancelled_at)
        self.assertEqual(payment.status, "succeeded")
        self.assertEqual(self.db.query(PaymentRefund).count(), 0)

    def test_renewal_uses_server_plan_price_and_extends_after_verified_checkout(self):
        self.complete_onboarding()
        membership = self.create_membership()
        original_end = membership.ends_at
        order = {"id": "order_gym_1", "amount": 150000, "currency": "INR"}
        with patch(f"{SERVICE}.create_order", return_value=order) as create_order:
            response = self.client.post(
                f"/api/v1/gymflow/memberships/{membership.membership_id}/renew",
                json={"amount": 1},
            )
            repeated = self.client.post(
                f"/api/v1/gymflow/memberships/{membership.membership_id}/renew"
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["amount"], 150000)
        self.assertEqual(repeated.json()["reference"], response.json()["reference"])
        self.assertEqual(create_order.call_count, 1)
        self.assertEqual(create_order.call_args.kwargs["amount"], Decimal("1500"))

        verified = self.verify(response.json()["reference"])
        self.assertEqual(verified.status_code, 200, verified.text)
        renewed = (
            self.db.query(GymMembership)
            .filter(
                GymMembership.user_id == self.member.user_id,
                GymMembership.payment_id.is_not(None),
            )
            .one()
        )
        self.assertEqual(
            self.db.query(GymMembership).filter_by(user_id=self.member.user_id).count(),
            2,
        )
        self.assertEqual(renewed.starts_at, original_end)
        self.assertEqual(renewed.ends_at, original_end + timedelta(days=90))

    def test_owner_report_is_scoped_and_includes_attendance_counts(self):
        Checkin.__table__.create(self.engine, checkfirst=True)
        now = utc_now()
        self.db.add_all(
            [
                GymMembership(
                    user_id=self.member.user_id,
                    gym_id="g1",
                    plan_id="p1",
                    plan_name="Quarterly",
                    amount_paid=Decimal("1500"),
                    status="active",
                    starts_at=now - timedelta(days=1),
                    ends_at=now + timedelta(days=89),
                ),
                GymMembership(
                    user_id=self.other_member.user_id,
                    gym_id="g1",
                    plan_id="p1",
                    plan_name="Quarterly",
                    amount_paid=Decimal("1500"),
                    status="cancelled",
                    starts_at=now - timedelta(days=20),
                    ends_at=now + timedelta(days=70),
                ),
                Checkin(
                    user_id=self.member.user_id,
                    gym_id="g1",
                    qr_nonce="qr-1",
                    status="confirmed",
                    created_at=now - timedelta(days=1),
                ),
            ]
        )
        self.db.commit()
        self.current_user = self.owner
        response = self.client.get("/api/v1/gymflow/owner/gyms/g1/operations-report?days=30")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["active_memberships"], 1)
        self.assertEqual(response.json()["cancelled_memberships"], 1)
        self.assertEqual(response.json()["checkins_total"], 1)
        self.assertEqual(response.json()["checkins_period"], 1)

        self.current_user = self.other_member
        forbidden = self.client.get("/api/v1/gymflow/owner/gyms/g1/operations-report")
        self.assertEqual(forbidden.status_code, 403, forbidden.text)


if __name__ == "__main__":
    unittest.main()
