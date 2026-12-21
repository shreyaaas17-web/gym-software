import unittest
from decimal import Decimal
from unittest.mock import patch

from sqlalchemy import text

from app.models.audit_logs import AuditLog
from app.models.financials import GymPayoutRequest
from app.models.gyms import Gym
from tests import test_payment_phase2 as payments


class GymPayoutRequestTests(unittest.TestCase):
    tearDown = payments.PaymentPhase2Tests.tearDown
    make_user = payments.PaymentPhase2Tests.make_user

    def setUp(self):
        payments.PaymentPhase2Tests.setUp(self)
        GymPayoutRequest.__table__.create(self.engine, checkfirst=True)
        metadata_column = AuditLog.__table__.c["metadata"]
        original_default = metadata_column.server_default
        try:
            metadata_column.server_default = text("'{}'")
            AuditLog.__table__.create(self.engine, checkfirst=True)
        finally:
            metadata_column.server_default = original_default
        self.owner = self.make_user("request-gym-owner", "gym_owner")
        self.admin = self.make_user("request-admin", "admin")
        self.db.add(
            Gym(
                gym_id="request-gym",
                owner_id=self.owner.user_id,
                name="Request Gym",
                address="Kolhapur",
                payout_currency="INR",
                status="active",
                subscription_tier="basic",
            )
        )
        self.db.commit()

    def test_owner_scoped_payout_request_and_admin_approval_are_record_only(self):
        self.current_user = self.owner
        with patch("app.services.paystack_service.requests.post") as provider_post:
            response = self.client.post(
                "/api/v1/owner/gyms/request-gym/payout-requests",
                json={"amount": "1250.50", "note": "Monthly settlement"},
            )
        self.assertEqual(response.status_code, 201, response.text)
        request = response.json()
        self.assertEqual(request["currency"], "INR")
        self.assertEqual(request["status"], "pending")
        self.assertEqual(request["requested_by"], self.owner.user_id)
        self.assertNotIn("recipient_code", request)
        provider_post.assert_not_called()

        own_requests = self.client.get(
            "/api/v1/owner/gyms/request-gym/payout-requests"
        )
        self.assertEqual(own_requests.status_code, 200, own_requests.text)
        self.assertEqual(len(own_requests.json()), 1)

        other_owner = self.make_user("other-request-owner", "gym_owner")
        self.current_user = other_owner
        denied = self.client.get(
            "/api/v1/owner/gyms/request-gym/payout-requests"
        )
        self.assertEqual(denied.status_code, 403, denied.text)

        self.current_user = self.admin
        queued = self.client.get(
            "/api/v1/admin/payout-requests?status=pending"
        )
        self.assertEqual(queued.status_code, 200, queued.text)
        self.assertEqual(queued.json()[0]["request_id"], request["request_id"])
        approved = self.client.post(
            f"/api/v1/admin/payout-requests/{request['request_id']}/decision",
            json={"decision": "approved", "note": "Reviewed for settlement"},
        )
        self.assertEqual(approved.status_code, 200, approved.text)
        self.assertEqual(approved.json()["status"], "approved")
        self.assertEqual(approved.json()["decision_by"], self.admin.user_id)
        self.assertEqual(approved.json()["decision_note"], "Reviewed for settlement")
        self.assertIsNotNone(approved.json()["decision_at"])
        audit_entry = self.db.query(AuditLog).filter(
            AuditLog.entity_id == request["request_id"]
        ).one()
        self.assertEqual(audit_entry.action, "gym_payout_request.approved_record_only")
        self.assertEqual(audit_entry.actor_user_id, self.admin.user_id)
        provider_post.assert_not_called()

        duplicate_decision = self.client.post(
            f"/api/v1/admin/payout-requests/{request['request_id']}/decision",
            json={"decision": "rejected"},
        )
        self.assertEqual(duplicate_decision.status_code, 409, duplicate_decision.text)
        saved = self.db.get(GymPayoutRequest, request["request_id"])
        self.assertEqual(saved.status, "approved")
        self.assertEqual(saved.amount, Decimal("1250.50"))

        self.current_user = self.owner
        pending = self.client.post(
            "/api/v1/owner/gyms/request-gym/payout-requests",
            json={"amount": "25.00"},
        )
        self.assertEqual(pending.status_code, 201, pending.text)
        self.current_user = self.admin
        rejected = self.client.post(
            f"/api/v1/admin/payout-requests/{pending.json()['request_id']}/decision",
            json={"decision": "rejected", "note": "Needs supporting documents"},
        )
        self.assertEqual(rejected.status_code, 200, rejected.text)
        self.assertEqual(rejected.json()["status"], "rejected")

    def test_payout_request_amount_is_positive_and_only_admin_can_decide(self):
        self.current_user = self.owner
        invalid = self.client.post(
            "/api/v1/owner/gyms/request-gym/payout-requests",
            json={"amount": "-1"},
        )
        self.assertEqual(invalid.status_code, 422, invalid.text)

        created = self.client.post(
            "/api/v1/owner/gyms/request-gym/payout-requests",
            json={"amount": "1.00"},
        )
        self.assertEqual(created.status_code, 201, created.text)
        denied = self.client.post(
            f"/api/v1/admin/payout-requests/{created.json()['request_id']}/decision",
            json={"decision": "approved"},
        )
        self.assertEqual(denied.status_code, 403, denied.text)

        member = self.make_user("payout-request-member", "gym_user")
        self.current_user = member
        denied_list = self.client.get("/api/v1/admin/payout-requests")
        self.assertEqual(denied_list.status_code, 403, denied_list.text)


if __name__ == "__main__":
    unittest.main()
