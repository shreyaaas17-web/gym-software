import unittest
import hashlib
import hmac
from decimal import Decimal
from unittest.mock import Mock, patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models
from app.core.database import Base, get_db
from app.core.dependencies import get_current_user
from app.core.time import utc_now
from app.core.config import settings
from app.main import app
from app.models.financials import (
    Invoice,
    Payment,
    PaymentReconciliationEvent,
    Subscription,
    SubscriptionTier,
)
from app.models.gyms import Gym
from app.models.member_profiles import MemberProfile
from app.models.offers import GymCampaign, GymOffer, GymOfferRedemption
from app.models.referrals import (
    GymReferralAttribution,
    GymReferralCreditLedger,
    GymReferralCreditReservation,
    GymReferralProgram,
    PaymentRefund,
    ReferralIdentity,
)
from app.models.users import User
from app.services.paystack_service import PaystackService
from app.services.razorpay_service import RazorpayService


class PaymentPhase2Tests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        json_defaults = [
            SubscriptionTier.__table__.c.features,
            Payment.__table__.c.payment_metadata,
            PaymentReconciliationEvent.__table__.c.payload,
        ]
        original_defaults = [column.server_default for column in json_defaults]
        try:
            json_defaults[0].server_default = text("'[]'")
            json_defaults[1].server_default = text("'{}'")
            json_defaults[2].server_default = text("'{}'")
            Base.metadata.create_all(
                self.engine,
                tables=[
                    User.__table__,
                    Gym.__table__,
                    SubscriptionTier.__table__,
                    Subscription.__table__,
                    Payment.__table__,
                    MemberProfile.__table__,
                    Invoice.__table__,
                    PaymentReconciliationEvent.__table__,
                    GymCampaign.__table__,
                    GymOffer.__table__,
                    GymOfferRedemption.__table__,
                    ReferralIdentity.__table__,
                    GymReferralProgram.__table__,
                    GymReferralAttribution.__table__,
                    GymReferralCreditReservation.__table__,
                    GymReferralCreditLedger.__table__,
                    PaymentRefund.__table__,
                ],
            )
        finally:
            for column, default in zip(json_defaults, original_defaults):
                column.server_default = default
        self.db = sessionmaker(bind=self.engine, autoflush=False)()
        self.member = self.make_user("payment-member", "gym_user")
        self.other_member = self.make_user("other-payment-member", "gym_user")
        self.tier = SubscriptionTier(
            tier_id="test-monthly",
            tier_name="Test Monthly",
            tier_type="user",
            price_monthly=Decimal("100.00"),
            features=[],
            is_active=True,
            duration_days=30,
        )
        self.db.add(self.tier)
        self.db.commit()
        self.current_user = self.member

        def override_db():
            yield self.db

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = lambda: self.current_user
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        self.db.close()
        self.engine.dispose()

    def make_user(self, user_id, role):
        user = User(
            user_id=user_id,
            full_name=user_id,
            email=f"{user_id}@example.test",
            password_hash="not-used",
            role=role,
            status="active",
        )
        self.db.add(user)
        self.db.flush()
        return user

    def complete_onboarding(self):
        self.db.add(
            MemberProfile(
                user_id=self.member.user_id,
                phone="+233201234567",
                emergency_contact_name="Emergency Contact",
                emergency_contact_phone="+233501234567",
                terms_accepted_at=utc_now(),
                onboarding_completed_at=utc_now(),
            )
        )
        self.db.commit()

    def initialize_payment(self):
        with (
            patch(
                "app.api.v1.payments.razorpay_service.create_order",
                return_value={
                    "id": "order_test_123",
                    "amount": 10000,
                    "currency": "INR",
                },
            ) as initialize,
            patch("app.api.v1.payments.write_audit_log"),
        ):
            response = self.client.post(
                "/api/v1/payments/initialize?tier_id=test-monthly"
            )
        self.assertEqual(response.status_code, 200, response.text)
        initialize.assert_called_once()
        self.assertEqual(response.json()["provider"], "razorpay")
        self.assertEqual(response.json()["currency"], "INR")
        reference = response.json()["reference"]
        self.assertEqual(
            self.db.get(Payment, reference).payment_metadata["razorpay_order_id"],
            "order_test_123",
        )
        return reference

    def test_checkout_requires_completed_member_onboarding(self):
        with patch(
            "app.api.v1.payments.razorpay_service.create_order"
        ) as initialize:
            response = self.client.post(
                "/api/v1/payments/initialize?tier_id=test-monthly"
            )

        self.assertEqual(response.status_code, 409, response.text)
        self.assertIn("Complete member onboarding", response.json()["detail"])
        initialize.assert_not_called()
        self.assertEqual(self.db.query(Subscription).count(), 0)
        self.assertEqual(self.db.query(Payment).count(), 0)

    def test_server_verification_issues_one_private_invoice(self):
        self.complete_onboarding()
        reference = self.initialize_payment()
        payment = self.db.get(Payment, reference)
        subscription = self.db.get(Subscription, payment.subscription_id)
        provider_result = {
            "id": "pay_test_123",
            "order_id": "order_test_123",
            "status": "success",
            "amount": 10000,
            "currency": "INR",
            "fees": 150,
            "metadata": {},
        }

        with (
            patch(
                "app.api.v1.payments.razorpay_service.verify_payment_signature",
                return_value=True,
            ) as verify_signature,
            patch(
                "app.api.v1.payments.razorpay_service.fetch_payment",
                return_value=provider_result,
            ) as verify,
            patch("app.api.v1.payments.write_audit_log"),
        ):
            response = self.client.post(
                f"/api/v1/payments/verify/{reference}",
                json={
                    "razorpay_order_id": "order_test_123",
                    "razorpay_payment_id": "pay_test_123",
                    "razorpay_signature": "valid",
                },
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["status"], "succeeded")
        verify_signature.assert_called_once_with(
            order_id="order_test_123",
            payment_id="pay_test_123",
            signature="valid",
        )
        verify.assert_called_once_with("pay_test_123")
        self.db.refresh(payment)
        self.db.refresh(subscription)
        self.assertEqual(payment.status, "succeeded")
        self.assertEqual(subscription.status, "active")
        self.assertEqual(self.db.query(Invoice).filter_by(payment_id=reference).count(), 1)

        invoice_list = self.client.get("/api/v1/payments/invoices")
        self.assertEqual(invoice_list.status_code, 200, invoice_list.text)
        invoice = invoice_list.json()[0]
        self.assertEqual(invoice["payment_id"], reference)
        self.assertEqual(invoice["amount"], "100.00")
        self.assertEqual(invoice["currency"], "INR")
        self.assertTrue(invoice["invoice_number"].startswith("IMP-"))

        self.current_user = self.other_member
        hidden = self.client.get(f"/api/v1/payments/invoices/{invoice['invoice_id']}")
        self.assertEqual(hidden.status_code, 404, hidden.text)

        self.current_user = self.member
        with patch(
            "app.api.v1.payments.razorpay_service.fetch_payment"
        ) as verify_again:
            repeated = self.client.post(f"/api/v1/payments/verify/{reference}")
        self.assertEqual(repeated.status_code, 200, repeated.text)
        self.assertEqual(repeated.json()["invoice_id"], invoice["invoice_id"])
        verify_again.assert_not_called()
        self.assertEqual(self.db.query(Invoice).filter_by(payment_id=reference).count(), 1)

    def test_browser_claim_does_not_replace_server_payment_verification(self):
        self.complete_onboarding()
        reference = self.initialize_payment()

        with (
            patch("app.api.v1.payments.razorpay_service.verify_payment_signature", return_value=True),
            patch(
                "app.api.v1.payments.razorpay_service.fetch_payment",
                return_value={
                    "status": "authorized",
                    "order_id": "order_test_123",
                    "amount": 10000,
                    "currency": "INR",
                    "metadata": {},
                },
            ) as verify,
        ):
            response = self.client.post(
                f"/api/v1/payments/verify/{reference}",
                json={
                    "razorpay_order_id": "order_test_123",
                    "razorpay_payment_id": "pay_test_123",
                    "razorpay_signature": "valid",
                },
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["status"], "pending")
        verify.assert_called_once_with("pay_test_123")
        self.assertEqual(self.db.query(Invoice).count(), 0)
        self.assertEqual(self.db.query(Subscription).one().status, "pending")

    def test_verification_also_requires_onboarding_for_pending_checkout(self):
        self.complete_onboarding()
        reference = self.initialize_payment()
        self.db.query(MemberProfile).filter_by(user_id=self.member.user_id).delete()
        self.db.commit()

        with patch(
            "app.api.v1.payments.razorpay_service.verify_payment_signature"
        ) as verify:
            response = self.client.post(
                f"/api/v1/payments/verify/{reference}",
                json={
                    "razorpay_order_id": "order_test_123",
                    "razorpay_payment_id": "pay_test_123",
                    "razorpay_signature": "valid",
                },
            )

        self.assertEqual(response.status_code, 409, response.text)
        verify.assert_not_called()
        self.assertEqual(self.db.query(Payment).filter_by(payment_id=reference).one().status, "pending")
        self.assertEqual(self.db.query(Invoice).count(), 0)

    def test_signed_webhook_success_also_issues_invoice(self):
        self.complete_onboarding()
        reference = self.initialize_payment()
        payment = self.db.get(Payment, reference)
        self.db.commit()
        event = {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_test_123",
                        "order_id": "order_test_123",
                        "amount": 10000,
                        "currency": "INR",
                        "status": "captured",
                        "fee": 150,
                    }
                }
            },
        }

        with (
            patch(
                "app.api.v1.payments.razorpay_service.verify_webhook_signature",
                return_value=True,
            ),
            patch("app.api.v1.payments.write_audit_log"),
        ):
            response = self.client.post(
                "/api/v1/payments/webhook",
                json=event,
                headers={"x-razorpay-signature": "test-signature"},
            )
            repeated = self.client.post(
                "/api/v1/payments/webhook",
                json=event,
                headers={"x-razorpay-signature": "test-signature"},
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(repeated.status_code, 200, repeated.text)
        self.assertEqual(self.db.query(Payment).filter_by(payment_id=reference, status="succeeded").count(), 1)
        self.assertEqual(self.db.query(Invoice).filter_by(payment_id=reference).count(), 1)

    def test_bad_razorpay_payment_signature_is_rejected(self):
        self.complete_onboarding()
        reference = self.initialize_payment()
        with (
            patch("app.api.v1.payments.razorpay_service.verify_payment_signature", return_value=False),
            patch("app.api.v1.payments.razorpay_service.fetch_payment") as fetch,
        ):
            response = self.client.post(
                f"/api/v1/payments/verify/{reference}",
                json={
                    "razorpay_order_id": "order_test_123",
                    "razorpay_payment_id": "pay_test_123",
                    "razorpay_signature": "tampered",
                },
            )
        self.assertEqual(response.status_code, 400, response.text)
        fetch.assert_not_called()
        self.assertEqual(self.db.get(Payment, reference).status, "pending")
        self.assertEqual(self.db.query(Invoice).count(), 0)

    def test_bad_razorpay_webhook_signature_is_rejected(self):
        self.complete_onboarding()
        reference = self.initialize_payment()
        with patch(
            "app.api.v1.payments.razorpay_service.verify_webhook_signature",
            return_value=False,
        ) as verify:
            response = self.client.post(
                "/api/v1/payments/webhook",
                json={"event": "payment.captured"},
                headers={"x-razorpay-signature": "tampered"},
            )
        self.assertEqual(response.status_code, 400, response.text)
        verify.assert_called_once()
        self.assertEqual(self.db.get(Payment, reference).status, "pending")
        self.assertEqual(self.db.query(Invoice).count(), 0)

    def test_server_rejects_razorpay_amount_or_currency_mismatch(self):
        self.complete_onboarding()
        reference = self.initialize_payment()
        with (
            patch("app.api.v1.payments.razorpay_service.verify_payment_signature", return_value=True),
            patch(
                "app.api.v1.payments.razorpay_service.fetch_payment",
                return_value={
                    "id": "pay_test_123",
                    "order_id": "order_test_123",
                    "status": "success",
                    "amount": 9900,
                    "currency": "INR",
                    "fees": 0,
                    "metadata": {},
                },
            ),
            patch("app.api.v1.payments.write_audit_log"),
        ):
            response = self.client.post(
                f"/api/v1/payments/verify/{reference}",
                json={
                    "razorpay_order_id": "order_test_123",
                    "razorpay_payment_id": "pay_test_123",
                    "razorpay_signature": "valid",
                },
            )
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(self.db.get(Payment, reference).status, "failed")
        self.assertEqual(self.db.query(Invoice).count(), 0)

    def test_disabled_paystack_payouts_refuse_without_provider_calls(self):
        previous = settings.PAYSTACK_PAYOUTS_ENABLED
        settings.PAYSTACK_PAYOUTS_ENABLED = False
        self.current_user = self.make_user("payout-admin", "admin")
        service = PaystackService()
        try:
            with patch("app.services.paystack_service.requests.post") as provider_request:
                response = self.client.post(
                    "/api/v1/admin/payouts/gyms/missing/payout-destination/verify"
                )
                self.assertEqual(response.status_code, 503, response.text)
                self.assertIn("Paystack payouts are disabled", response.json()["detail"])
                process_response = self.client.post(
                    "/api/v1/admin/payouts/missing/process",
                    json={"retry": False},
                )
                self.assertEqual(process_response.status_code, 503, process_response.text)
                with self.assertRaises(HTTPException) as raised:
                    service.create_transfer(
                        amount=Decimal("10.00"),
                        recipient_code="recipient-test",
                        reference="payout-test",
                    )
                self.assertEqual(raised.exception.status_code, 503)
                provider_request.assert_not_called()
        finally:
            settings.PAYSTACK_PAYOUTS_ENABLED = previous

    def test_legacy_paystack_payment_remains_readable(self):
        legacy = Payment(
            user_id=self.member.user_id,
            amount=Decimal("100.00"),
            net_amount=Decimal("100.00"),
            status="pending",
            payment_type="subscription",
            provider="paystack",
            payment_metadata={"currency": "GHS"},
        )
        self.db.add(legacy)
        self.db.commit()
        response = self.client.get("/api/v1/member/subscription")
        self.assertEqual(response.status_code, 200, response.text)
        row = next(item for item in response.json()["payments"] if item["payment_id"] == legacy.payment_id)
        self.assertEqual(row["provider"], "paystack")

    def test_razorpay_signature_helpers_reject_tampering(self):
        service = RazorpayService()
        service.key_id = "rzp_test_dummy"
        service.key_secret = "test-secret"
        service.webhook_secret = "webhook-secret"
        payment_signature = hmac.new(
            b"test-secret",
            b"order_test|pay_test",
            hashlib.sha256,
        ).hexdigest()
        webhook_body = b'{"event":"payment.captured"}'
        webhook_signature = hmac.new(
            b"webhook-secret",
            webhook_body,
            hashlib.sha256,
        ).hexdigest()
        self.assertTrue(
            service.verify_payment_signature(
                order_id="order_test",
                payment_id="pay_test",
                signature=payment_signature,
            )
        )
        self.assertTrue(service.verify_webhook_signature(webhook_body, webhook_signature))
        self.assertFalse(
            service.verify_payment_signature(
                order_id="order_test",
                payment_id="pay_test",
                signature="invalid",
            )
        )
        self.assertFalse(service.verify_webhook_signature(webhook_body, "invalid"))

    def test_razorpay_order_uses_server_amount_and_test_key(self):
        service = RazorpayService()
        service.key_id = "rzp_test_dummy"
        service.key_secret = "test-secret"
        provider_response = Mock()
        provider_response.status_code = 201
        provider_response.json.return_value = {
            "id": "order_test_123",
            "amount": 10000,
            "currency": "INR",
        }
        with patch(
            "app.services.razorpay_service.requests.post",
            return_value=provider_response,
        ) as create_order:
            order = service.create_order(
                amount=Decimal("100.00"),
                receipt="payment-reference",
                notes={"user_id": "member"},
            )
        self.assertEqual(order["id"], "order_test_123")
        self.assertEqual(create_order.call_args.kwargs["json"]["amount"], 10000)
        self.assertEqual(create_order.call_args.kwargs["json"]["currency"], "INR")
        self.assertEqual(create_order.call_args.kwargs["auth"], ("rzp_test_dummy", "test-secret"))

    def test_razorpay_live_key_is_blocked_before_provider_request(self):
        service = RazorpayService()
        service.key_id = "rzp_live_dummy"
        service.key_secret = "not-used"
        with patch("app.services.razorpay_service.requests.post") as provider_request:
            with self.assertRaises(HTTPException) as raised:
                service.create_order(
                    amount=Decimal("100.00"),
                    receipt="payment-reference",
                    notes={},
                )
        self.assertEqual(raised.exception.status_code, 503)
        provider_request.assert_not_called()

    def test_live_credentials_are_blocked_before_provider_request(self):
        service = PaystackService()
        service.secret_key = "sk_live_dummy"
        service.public_key = "pk_live_dummy"
        service.headers["Authorization"] = "Bearer sk_live_dummy"

        with patch("app.services.paystack_service.requests.post") as provider_request:
            with self.assertRaises(HTTPException) as raised:
                service.initialize_transaction(
                    email="member@example.test",
                    amount=Decimal("100.00"),
                    reference="dummy-reference",
                    callback_url=None,
                )

        self.assertEqual(raised.exception.status_code, 503)
        provider_request.assert_not_called()

    def test_dummy_test_credentials_are_allowed_for_mocked_provider(self):
        service = PaystackService()
        service.secret_key = "sk_test_dummy"
        service.public_key = "pk_test_dummy"
        service.headers["Authorization"] = "Bearer sk_test_dummy"
        provider_response = Mock()
        provider_response.status_code = 200
        provider_response.json.return_value = {
            "status": True,
            "data": {"authorization_url": "https://checkout.paystack.com/test"},
        }

        with patch(
            "app.services.paystack_service.requests.post",
            return_value=provider_response,
        ) as provider_request:
            result = service.initialize_transaction(
                email="member@example.test",
                amount=Decimal("100.00"),
                reference="dummy-reference",
                callback_url=None,
            )

        self.assertEqual(result["authorization_url"], "https://checkout.paystack.com/test")
        provider_request.assert_called_once()


if __name__ == "__main__":
    unittest.main()
