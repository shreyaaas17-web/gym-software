import unittest
from datetime import timedelta

from sqlalchemy import text

from app.core.dependencies import get_current_user
from app.main import app
from app.core.time import utc_now
from app.models.audit_logs import AuditLog
from app.models.support import SupportRequest
from tests import test_payment_phase2 as payments


class SupportRequestTests(unittest.TestCase):
    tearDown = payments.PaymentPhase2Tests.tearDown
    make_user = payments.PaymentPhase2Tests.make_user

    def setUp(self):
        payments.PaymentPhase2Tests.setUp(self)
        SupportRequest.__table__.create(self.engine, checkfirst=True)
        metadata_column = AuditLog.__table__.c["metadata"]
        original_default = metadata_column.server_default
        try:
            metadata_column.server_default = text("'{}'")
            AuditLog.__table__.create(self.engine, checkfirst=True)
        finally:
            metadata_column.server_default = original_default
        self.admin = self.make_user("support-admin", "admin")
        self.other_member = self.make_user("support-other-member", "gym_user")

    def test_support_requests_are_private_and_admin_responses_are_audited(self):
        created = self.client.post(
            "/api/v1/support/requests",
            json={
                "subject": "Membership access",
                "category": "membership",
                "message": "I cannot access my active gym membership.",
            },
        )
        self.assertEqual(created.status_code, 201, created.text)
        request_id = created.json()["request_id"]
        self.assertEqual(created.json()["status"], "open")

        self.current_user = self.other_member
        self.assertEqual(self.client.get("/api/v1/support/requests").json(), [])
        hidden = self.client.get(f"/api/v1/support/requests/{request_id}")
        self.assertEqual(hidden.status_code, 404)

        self.current_user = self.admin
        queue = self.client.get("/api/v1/admin/support/requests?status=open")
        self.assertEqual(queue.status_code, 200, queue.text)
        self.assertEqual(queue.json()[0]["request_id"], request_id)
        response = self.client.patch(
            f"/api/v1/admin/support/requests/{request_id}",
            json={"status": "resolved", "admin_response": "Access has been restored."},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["status"], "resolved")
        self.assertEqual(response.json()["admin_response"], "Access has been restored.")
        self.assertIsNotNone(response.json()["resolved_at"])
        self.assertEqual(
            self.db.query(AuditLog).filter(
                AuditLog.action == "support_request.updated"
            ).count(),
            1,
        )
        audit_rows = self.client.get(
            "/api/v1/admin/audit-logs/?action=support_request.updated"
        )
        self.assertEqual(audit_rows.status_code, 200, audit_rows.text)
        self.assertEqual(len(audit_rows.json()), 1)
        self.assertNotIn(
            "Access has been restored.",
            str(audit_rows.json()[0]["metadata"]),
        )

        self.current_user = self.member
        own_request = self.client.get(f"/api/v1/support/requests/{request_id}")
        self.assertEqual(own_request.status_code, 200, own_request.text)
        self.assertEqual(own_request.json()["admin_response"], "Access has been restored.")

        self.current_user = self.admin
        reopened = self.client.patch(
            f"/api/v1/admin/support/requests/{request_id}",
            json={"status": "in_progress"},
        )
        self.assertEqual(reopened.status_code, 200, reopened.text)
        self.assertIsNone(reopened.json()["resolved_at"])

    def test_support_routes_require_auth_and_validate_requests(self):
        user = self.current_user
        self.current_user = self.other_member
        denied = self.client.get("/api/v1/admin/support/requests")
        self.assertEqual(denied.status_code, 403)
        invalid = self.client.post(
            "/api/v1/support/requests",
            json={"subject": "Help", "category": "unknown", "message": "Short"},
        )
        self.assertEqual(invalid.status_code, 422)
        whitespace_only = self.client.post(
            "/api/v1/support/requests",
            json={
                "subject": "Valid subject",
                "category": "other",
                "message": "          ",
            },
        )
        self.assertEqual(whitespace_only.status_code, 422)

        auth_override = app.dependency_overrides.pop(get_current_user)
        try:
            unauthenticated = self.client.get("/api/v1/support/requests")
            self.assertIn(unauthenticated.status_code, {401, 403})
        finally:
            app.dependency_overrides[get_current_user] = auth_override
        self.current_user = user

    def test_only_superadmin_can_purge_audit_logs_and_purge_is_logged(self):
        old_entry = AuditLog(
            category="crud",
            action="old.entry",
            entity_type="user",
            audit_metadata={},
            created_at=utc_now() - timedelta(days=40),
        )
        self.db.add(old_entry)
        self.db.commit()
        old_entry_id = old_entry.audit_log_id

        self.current_user = self.admin
        denied = self.client.delete("/api/v1/admin/audit-logs/purge?keep_days=30")
        self.assertEqual(denied.status_code, 403)
        self.assertIsNotNone(self.db.get(AuditLog, old_entry_id))

        superadmin = self.make_user("support-superadmin", "superadmin")
        self.current_user = superadmin
        purged = self.client.delete("/api/v1/admin/audit-logs/purge?keep_days=30")
        self.assertEqual(purged.status_code, 200, purged.text)
        self.assertEqual(purged.json()["deleted"], 1)
        self.assertIsNone(self.db.get(AuditLog, old_entry_id))
        self.assertEqual(
            self.db.query(AuditLog)
            .filter(AuditLog.action == "audit_logs.purged")
            .count(),
            1,
        )
