import unittest
from datetime import timedelta
from decimal import Decimal

from app.core.time import utc_now
from app.models.financials import Payment
from app.models.gyms import Gym
from app.models.memberships import GymPlan, GymMembership
from app.models.offers import GymCampaign, GymOffer, GymOfferRedemption
from app.models.referrals import (
    GymReferralAttribution,
    GymReferralCreditLedger,
    PaymentRefund,
)
from app.models.verifications import VerificationApplication
from tests import test_payment_phase2 as payments


class GymCampaignReportTests(unittest.TestCase):
    tearDown = payments.PaymentPhase2Tests.tearDown
    make_user = payments.PaymentPhase2Tests.make_user

    def setUp(self):
        payments.PaymentPhase2Tests.setUp(self)
        for table in (GymPlan, GymMembership, VerificationApplication):
            table.__table__.create(self.engine, checkfirst=True)
        self.owner = self.make_user("report-owner", "gym_owner")
        self.other_owner = self.make_user("other-report-owner", "gym_owner")
        self.admin = self.make_user("report-admin", "admin")
        self.db.add_all(
            [
                Gym(gym_id="g1", owner_id=self.owner.user_id, name="Report Gym", address="Pune",
                    status="active", subscription_tier="basic"),
                Gym(gym_id="g2", owner_id=self.other_owner.user_id, name="Other Report Gym", address="Mumbai",
                    status="active", subscription_tier="basic"),
            ]
        )
        self.db.add(
            VerificationApplication(applicant_type="gym_owner", applicant_id=self.owner.user_id, status="approved")
        )
        now = utc_now()
        self.db.add_all(
            [
                GymCampaign(
                    campaign_id="campaign-1",
                    gym_id="g1",
                    created_by=self.owner.user_id,
                    name="Launch campaign",
                ),
                GymCampaign(
                    campaign_id="campaign-2",
                    gym_id="g2",
                    created_by=self.other_owner.user_id,
                    name="Other campaign",
                ),
                GymOffer(
                    offer_id="offer-1",
                    campaign_id="campaign-1",
                    gym_id="g1",
                    code="SAVE10",
                    discount_type="fixed",
                    discount_value=1000,
                    starts_at=now - timedelta(days=1),
                    ends_at=now + timedelta(days=1),
                ),
                Payment(
                    payment_id="payment-offer-report",
                    user_id=self.member.user_id,
                    gym_id="g1",
                    amount=Decimal("1490.00"),
                    fee=Decimal("0"),
                    net_amount=Decimal("1490.00"),
                    status="refunded",
                    payment_type="other",
                    provider="razorpay",
                    provider_payment_id="pay-offer-report",
                    payment_metadata={
                        "kind": "gym_membership",
                        "offer_id": "offer-1",
                        "discount_paise": 1000,
                    },
                ),
                Payment(
                    payment_id="payment-referral-report",
                    user_id=self.member.user_id,
                    gym_id="g1",
                    amount=Decimal("1500.00"),
                    fee=Decimal("0"),
                    net_amount=Decimal("1500.00"),
                    status="succeeded",
                    payment_type="other",
                    provider="razorpay",
                    provider_payment_id="pay-referral-report",
                    payment_metadata={
                        "kind": "gym_membership",
                        "referral_attribution_id": "attribution-report",
                        "referral_discount_paise": 0,
                    },
                ),
                PaymentRefund(
                    provider_refund_id="refund-report",
                    payment_id="payment-offer-report",
                    amount_paise=10000,
                    currency="INR",
                    status="processed",
                ),
                GymOfferRedemption(
                    offer_id="offer-1",
                    user_id=self.member.user_id,
                    payment_id="payment-offer-report",
                    status="redeemed",
                    base_amount_paise=150000,
                    discount_paise=1000,
                    payable_paise=149000,
                ),
                GymReferralAttribution(
                    attribution_id="attribution-report",
                    gym_id="g1",
                    referrer_user_id=self.other_member.user_id,
                    invitee_user_id=self.member.user_id,
                    referral_code="PRIVATE123",
                    referrer_credit_paise=3000,
                    qualified_payment_id="payment-referral-report",
                    qualified_at=now,
                ),
                GymReferralCreditLedger(
                    user_id=self.other_member.user_id,
                    gym_id="g1",
                    attribution_id="attribution-report",
                    payment_id="payment-referral-report",
                    entry_type="earned",
                    amount_delta_paise=3000,
                    idempotency_key="report-earned",
                ),
            ]
        )
        self.db.commit()

    def test_owner_report_is_scoped_and_contains_only_aggregates(self):
        self.current_user = self.owner
        response = self.client.get("/api/v1/gymflow/owner/gyms/g1/campaign-report")
        self.assertEqual(response.status_code, 200, response.text)
        report = response.json()
        self.assertEqual(len(report["campaigns"]), 1)
        self.assertEqual(report["campaigns"][0]["captured_payments"], 1)
        self.assertEqual(report["campaigns"][0]["gross_collected_paise"], 149000)
        self.assertEqual(report["campaigns"][0]["refunds_paise"], 10000)
        self.assertEqual(report["campaigns"][0]["net_collected_paise"], 139000)
        self.assertEqual(report["referrals"]["qualified_referrals"], 1)
        self.assertEqual(report["referrals"]["earned_credit_paise"], 3000)
        for private_value in (
            self.member.email,
            self.member.full_name,
            self.other_member.email,
            "PRIVATE123",
            self.member.user_id,
            self.other_member.user_id,
        ):
            self.assertNotIn(private_value, response.text)

        forbidden = self.client.get("/api/v1/gymflow/owner/gyms/g2/campaign-report")
        self.assertEqual(forbidden.status_code, 403)

    def test_platform_admin_report_aggregates_campaigns(self):
        self.current_user = self.admin
        response = self.client.get("/api/v1/gymflow/admin/campaign-reports")
        self.assertEqual(response.status_code, 200, response.text)
        report = response.json()
        self.assertEqual({row["campaign_name"] for row in report["campaigns"]}, {
            "Launch campaign",
            "Other campaign",
        })
        self.assertEqual(report["referrals"]["qualified_referrals"], 1)
        self.assertNotIn(self.member.email, response.text)

    def test_member_cannot_read_owner_or_admin_reports(self):
        self.current_user = self.member
        self.assertEqual(
            self.client.get("/api/v1/gymflow/owner/gyms/g1/campaign-report").status_code,
            403,
        )
        self.assertEqual(self.client.get("/api/v1/gymflow/admin/campaign-reports").status_code, 403)


if __name__ == "__main__":
    unittest.main()
