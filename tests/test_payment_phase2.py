import unittest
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
from app.main import app
from app.models.financials import Invoice, Payment, Subscription, SubscriptionTier
from app.models.gyms import Gym
from app.models.member_profiles import MemberProfile
from app.models.users import User
from app.services.paystack_service import PaystackService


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
        ]
        original_defaults = [column.server_default for column in json_defaults]
        try:
            json_defaults[0].server_default = text("'[]'")
            json_defaults[1].server_default = text("'{}'")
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
                "app.api.v1.payments.paystack_service.initialize_transaction",
                return_value={"authorization_url": "https://checkout.paystack.com/test"},
            ) as initialize,
            patch("app.api.v1.payments.write_audit_log"),
        ):
            response = self.client.post(
                "/api/v1/payments/initialize?tier_id=test-monthly"
            )
        self.assertEqual(response.status_code, 200, response.text)
        initialize.assert_called_once()
        return response.json()["reference"]

    def test_checkout_requires_completed_member_onboarding(self):
        with patch(
            "app.api.v1.payments.paystack_service.initialize_transaction"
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
            "id": 12345,
            "status": "success",
            "amount": 10000,
            "currency": "GHS",
            "fees": 150,
            "metadata": {
                "user_id": self.member.user_id,
                "subscription_id": subscription.subscription_id,
            },
        }

        with (
            patch(
                "app.api.v1.payments.paystack_service.verify_transaction",
                return_value=provider_result,
            ) as verify,
            patch("app.api.v1.payments.write_audit_log"),
        ):
            response = self.client.post(f"/api/v1/payments/verify/{reference}")

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["status"], "succeeded")
        verify.assert_called_once_with(reference)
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
        self.assertEqual(invoice["currency"], "GHS")
        self.assertTrue(invoice["invoice_number"].startswith("IMP-"))

        self.current_user = self.other_member
        hidden = self.client.get(f"/api/v1/payments/invoices/{invoice['invoice_id']}")
        self.assertEqual(hidden.status_code, 404, hidden.text)

        self.current_user = self.member
        with patch(
            "app.api.v1.payments.paystack_service.verify_transaction"
        ) as verify_again:
            repeated = self.client.post(f"/api/v1/payments/verify/{reference}")
        self.assertEqual(repeated.status_code, 200, repeated.text)
        self.assertEqual(repeated.json()["invoice_id"], invoice["invoice_id"])
        verify_again.assert_not_called()
        self.assertEqual(self.db.query(Invoice).filter_by(payment_id=reference).count(), 1)

    def test_browser_claim_does_not_replace_server_payment_verification(self):
        self.complete_onboarding()
        reference = self.initialize_payment()

        with patch(
            "app.api.v1.payments.paystack_service.verify_transaction",
            return_value={
                "status": "pending",
                "amount": 10000,
                "currency": "GHS",
                "metadata": {},
            },
        ) as verify:
            response = self.client.post(
                f"/api/v1/payments/verify/{reference}",
                json={"status": "success", "amount": 10000},
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["status"], "pending")
        verify.assert_called_once_with(reference)
        self.assertEqual(self.db.query(Invoice).count(), 0)
        self.assertEqual(self.db.query(Subscription).one().status, "pending")

    def test_verification_also_requires_onboarding_for_pending_checkout(self):
        self.complete_onboarding()
        reference = self.initialize_payment()
        self.db.query(MemberProfile).filter_by(user_id=self.member.user_id).delete()
        self.db.commit()

        with patch(
            "app.api.v1.payments.paystack_service.verify_transaction"
        ) as verify:
            response = self.client.post(f"/api/v1/payments/verify/{reference}")

        self.assertEqual(response.status_code, 409, response.text)
        verify.assert_not_called()
        self.assertEqual(self.db.query(Payment).filter_by(payment_id=reference).one().status, "pending")
        self.assertEqual(self.db.query(Invoice).count(), 0)

    def test_signed_webhook_success_also_issues_invoice(self):
        self.complete_onboarding()
        reference = self.initialize_payment()
        payment = self.db.get(Payment, reference)
        subscription = self.db.get(Subscription, payment.subscription_id)
        subscription_id = subscription.subscription_id
        member_id = self.member.user_id
        self.db.commit()
        event = {
            "event": "charge.success",
            "data": {
                "id": 12345,
                "reference": reference,
                "amount": 10000,
                "currency": "GHS",
                "fees": 150,
                "metadata": {
                    "user_id": member_id,
                    "subscription_id": subscription_id,
                },
            },
        }

        with (
            patch(
                "app.api.v1.payments.paystack_service.verify_webhook_signature",
                return_value=True,
            ),
            patch("app.api.v1.payments.write_audit_log"),
        ):
            response = self.client.post(
                "/api/v1/payments/webhook",
                json=event,
                headers={"x-paystack-signature": "test-signature"},
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.db.query(Payment).filter_by(payment_id=reference, status="succeeded").count(), 1)
        self.assertEqual(self.db.query(Invoice).filter_by(payment_id=reference).count(), 1)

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
